"""Select using earlier feedback only. Pin decisions before computing test costs."""

import json
from collections import defaultdict
from datetime import date

import numpy as np
from common import HOURS, SETS, SPAN, deadline, digest, money, need, read, save, write
from fit import BASE, LEVEL, labels, reports

PAIRS = ((48, 24), (72, 48), (72, 24))
LEARNERS = ("tree", "linear", "attention")
NAMES = tuple(a + "_" + b for a in LEARNERS for b in "DW")
MENUS = {"all": tuple(range(6)), **{name: (2 * i, 2 * i + 1) for i, name in enumerate(LEARNERS)}}
TASKS = ("Dst", "Kp", "entry", "occupancy")
YEAR = tuple(range(1981, 2027))
PCT = (0, 1, 5, 10, 25, 100)
METHODS = ("ordinary", "file", "per_lead")
ARMS = ("scheduled", "complete", "older")


def load_years(data):
    ax = json.loads((data / "axes.json").read_bytes())["axes"]
    traces = json.loads((data / "clocks.json").read_bytes())
    need(
        ax["year"] == list(range(1975, 2027))
        and tuple(ax["target"]) == TASKS
        and tuple(ax["estimator"][:3]) == LEARNERS
        and ax["subset"][:8] == [format(j, "03b") for j in range(8)],
        "Axes",
    )
    with np.load(data / "losses.npz", allow_pickle=False) as panel:
        n = panel["subset_n"][:, :8]
        loss = panel["subset_sq"][:, :8, :3]
        need(
            n.shape == (52, 8)
            and loss.shape == (52, 8, 3, 13, 4)
            and np.all(n >= 0)
            and np.isfinite(loss).all()
            and np.all(loss >= 0),
            "Loss counts",
        )
        need(
            np.array_equal(n.sum(1), panel["n"].sum(1))
            and int(n[:-1].sum()) == 147800
            and int(n[-1].sum()) == 2160,
            "Scheduled D2 keys",
        )
    for i, y in enumerate(ax["year"]):
        t = traces[str(y)]
        need(
            t["year"] == y
            and t["train_release"] < t["cut"] == deadline(y) < t["first_issue"] < t["first_v"]
            and t["n_test"] == n[i].sum()
            and t["complete_windows"]
            == [int(n[i, np.arange(8) & b != 0].sum()) for b in (4, 2, 1)],
            "Window check",
        )
    return ax, n, loss


def d2(model, pair):
    ax, n, loss = model
    old, new = pair
    v = [ax["view"].index(f"h{old}_{new}" + s) for s in "DW"]
    costs = loss[:, :, :, v, :].reshape(52, 8, 6, 4)
    prev, now = (np.arange(8) & (2 ** (j // 24 - 1)) != 0 for j in pair)
    out = {}
    for a, mask in zip(ARMS, (np.ones(8, bool), prev & now, prev)):
        out[a] = (n[:, mask].sum(1), costs[:, mask].sum(1))
    return out


def d2_select(model):
    for pair in PAIRS:
        panel = d2(model, pair)
        for y in YEAR:
            s = slice(y - 6 - 1975, y - 1 - 1975)
            need(
                s.stop - s.start == 5
                and s.stop + 1974 == y - 2
                and str(y - 2) + "-12-31" < deadline(y),
                "D2 training boundary",
            )
            for a, (n, loss) in panel.items():
                count = int(n[s].sum())
                costs = loss[s].sum(0)
                for j, target in enumerate(TASKS):
                    for menu, opts in MENUS.items():
                        i = min(opts, key=lambda i: costs[i, j]) if count else opts[0]
                        yield dict(
                            old=pair[0],
                            new=pair[1],
                            year=y,
                            target=target,
                            menu=menu,
                            selector=a,
                            first=y - 6,
                            last=y - 2,
                            validation_keys=count,
                            selected=NAMES[i],
                            best_sum=money(costs[i, j]),
                        )


def issued(folder):
    sig = json.loads((folder / "frozen.json").read_bytes())
    need(
        sig["issued"]
        == digest(folder / "issued.csv")
        == "56f413f298298eac380db146fd17867e5c8111ace131bc6a2086ec9bff3b8daa",
        "Numerical drift",
    )
    rows = {s: defaultdict(dict) for s in SETS}
    for r in read(folder / "issued.csv"):
        d = r["decision"]
        h = int(r["lead"])
        group = rows[r["clock"]][d]
        need(
            h not in group
            and h in HOURS
            and (date.fromisoformat(r["target"]) - date.fromisoformat(d)).days * 24 == h + 3,
            "Key",
        )
        group[h] = r
    for s, tab in rows.items():
        _, a, b = SPAN[s]
        n = (date.fromisoformat(b) - date(a, 1, 1)).days + 1
        need(len(tab) == n + 2 and sum(map(len, tab.values())) == 3 * n, "Edges")
        need(
            all(
                len({(r["pair"], r["doc"], r["stamp"], r["x"]) for r in doc.values()}) == 1
                for doc in tab.values()
            ),
            "File coherence",
        )
    return rows


def prior(ledger, truth, cut):
    groups = {}
    last = ""
    for d, doc in ledger.items():
        if (
            d >= cut[:10]
            or tuple(doc) != HOURS
            or any(r["target"] >= cut[:10] for r in doc.values())
        ):
            continue
        if all(r["target"] in truth and truth[r["target"]][1] < cut for r in doc.values()):
            groups[d] = doc
            last = max(last, *(truth[r["target"]][1] for r in doc.values()))
    return groups, last


def risks(groups, truth, policies=None):
    # Costs[rival, report, lead] plus the cost of any policy that was
    # selected by a prior fold. Zero at out-of-schedule boundaries.
    costs = []
    extra = policies or {}
    m = len(BASE)
    exact = 0
    files = []
    for d, doc in groups.items():
        vals = np.zeros((m + len(extra), 3), dtype=np.int64)
        for h, r in doc.items():
            target = r["target"]
            y = truth[target][0] * LEVEL
            point = [abs(int(r[a]) - y) for a in BASE]
            for mapping in extra.values():
                point.append(point[mapping[int(target[:4])]])
            vals[:, HOURS.index(h)] = point
            if r["pair"] == "0":
                need(len(set(point)) == 1, "Fallback")
        exact += len(doc)
        if next(iter(doc.values()))["pair"] == "1":
            files.append(d)
        costs.append(vals)
    if not costs:
        return (
            0,
            0,
            [0] * (m + len(extra)),
            {mode: {p: [0] * (m + len(extra)) for p in PCT} for mode in METHODS},
        )
    a = np.stack(costs, axis=1)
    demand = [next(iter(t.values()))["pair"] == "1" for t in groups.values()]
    need(int(a.max()) * a.shape[1] * 6 < 2**63 and (a >= 0).all(), "Integer range")
    plain = a.sum((1, 2)).tolist()
    by = {p: len(files) * p // 100 for p in PCT}
    scores = {s: {p: [0] * len(a) for p in PCT} for s in METHODS}
    for p in PCT:
        scores["ordinary"][p] = [v - min(plain[:m]) for v in plain]
    for i in range(len(a)):
        for other in range(m):
            # Worst excess = nominal excess + largest positive forgone advantages.
            e = plain[i] - plain[other]
            adv = (a[other] - a[i])[demand]
            ranked = np.sort(np.maximum(0, adv.sum(1)))[::-1].cumsum()
            independent = np.sort(np.maximum(0, adv), axis=0)[::-1].sum(1).cumsum()
            for p, k in by.items():
                for key, row in [("file", ranked), ("per_lead", independent)]:
                    delta = e + (int(row[k - 1]) if k else 0)
                    scores[key][p][i] = max(scores[key][p][i], delta)
    need(scores["file"][0] == scores["ordinary"][0] == scores["per_lead"][0], "Nominal risk")
    return exact, len(files), plain, scores


def feedback(data, k, source):
    if source == "DSD":
        return labels(data)
    return {str(d): (v[1], v[0]) for d, v in reports(data, k).items()}


def radio_select(data, by_clock):
    for k in SETS:
        _, a, b = SPAN[k]
        for source in ("RSGA", "DSD"):
            truth = feedback(data, k, source)
            for y in range(a, int(b[:4]) + 1):
                cut = deadline(y)
                seen, last = prior(by_clock[k], truth, cut)
                need(
                    last
                    < cut
                    < min(
                        d
                        for d, doc in by_clock[k].items()
                        if any(r["target"][:4] == str(y) for r in doc.values())
                    ),
                    "Selection timing",
                )
                n, count, _, scores = risks(seen, truth)
                need(n == len(seen) * 3, "Feedback group")
                for p in PCT:
                    for mode in METHODS:
                        row = scores[mode][p]
                        best = row.index(min(row))
                        yield dict(
                            clock=k,
                            feedback=source,
                            year=y,
                            cut=cut,
                            last=last,
                            groups=len(seen),
                            files=count,
                            pct=p,
                            k=count * p // 100,
                            criterion=mode,
                            selected=BASE[best],
                            **{
                                a: money(c, n * LEVEL) if n else ""
                                for a, c in zip(BASE, row, strict=True)
                            },
                        )


def choose(data, forecasts, out):
    out.mkdir(parents=True, exist_ok=False)
    write(out / "d2.csv", d2_select(load_years(data)))
    write(out / "d6.csv", radio_select(data, issued(forecasts)))
    save(out / "frozen.json", {k: digest(out / (k + ".csv")) for k in ("d2", "d6")})
