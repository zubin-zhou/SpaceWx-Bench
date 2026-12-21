"""File association diagnostics. Loss arithmetic is integral in half sfu."""

import json
from bisect import bisect_left
from collections import Counter, defaultdict
from itertools import accumulate

from forecast import read_panel, screens
from wxio import (
    CREDIT,
    DAY,
    HERE,
    ISO,
    PAIRS,
    PANELS,
    archive,
    check,
    data_rows,
    dump,
    load_bundle,
    put,
    ratio,
    sha,
    table,
)


def sealed(root):
    token = json.loads((HERE / "seal.json").read_bytes())
    check(sha((HERE / "screens.json").read_bytes()) == token["screens"], "input record")
    check(sha((HERE / "issued.json").read_bytes()) == token["issued_json"], "seal record")
    keys = json.loads((HERE / "issued.json").read_bytes())
    check(json.loads((root / "issued.json").read_bytes()) == keys, "forecast identity")
    return load_bundle(root / "issued.zip", keys)


def truth():
    payload = load_bundle(HERE / "inputs.zip", json.loads((HERE / "inputs.json").read_bytes()))
    return {r["day"]: int(r["flux"]) * 2 for r in data_rows(payload["target.csv"]) if r["flux"]}


def grid(rows, panel, y):
    start, end = PANELS[panel]
    seen = set()
    for r in rows:
        d, t, n = ISO(r["day"]), ISO(r["target"]), r["step"]
        check(
            1 <= n <= 3
            and start <= str(t) <= end
            and d == t - (n - int(panel.startswith("B"))) * DAY,
            "key",
        )
        key = (t, n)
        check(key not in seen, "duplicate use")
        seen.add(key)
        r["y"] = y.get(str(t))
    check(len(seen) == 3 * ((ISO(end) - ISO(start)).days + 1), "calendar count")
    return rows


def loss(r, k):
    return abs(r[k] - r["y"])


def gain(r, a, b):
    return loss(r, a) - loss(r, b)


def complete(rows):
    groups = defaultdict(list)
    for r in rows:
        if r["active"] and r["y"] is not None:
            groups[r["day"]].append(r)
    out = {}
    for d, v in groups.items():
        if len(v) == 3:
            v = sorted(v, key=lambda r: r["step"])
            check(
                [r["step"] for r in v] == [1, 2, 3]
                and len({(r["observation"], r["forecast"], r["x"]) for r in v}) == 1,
                "links",
            )
            out[d] = v
    return out


def by_file(rows, pair):
    a, b = PAIRS[pair]
    files = defaultdict(lambda: [0, 0, 0])
    for r in rows:
        if r["y"] is None:
            continue
        if r["active"]:
            files[r["day"]][r["step"] - 1] = gain(r, a, b)
        else:
            check(gain(r, a, b) == 0, "unequal fallback")
    return dict(files)


def triple(groups, pair, steps=(1, 2, 3)):
    return {d: tuple(gain(v[i - 1], *PAIRS[pair]) for i in steps) for d, v in groups.items()}


def rearrange(documents, extra=None):
    # Keep the calendar month, optionally also the exact reading.
    groups = defaultdict(list)
    for d, g in documents.items():
        groups[d[:7], None if extra is None else extra[d]].append(g)
    for k, block in groups.items():
        # Every column is permuted independently, without changing a paired loss.
        yield from zip(*(sorted(v, reverse=True) for v in zip(*block, strict=True)), strict=True)


def prefix(values):
    return list(accumulate(sorted((max(0, v) for v in values), reverse=True), initial=0))


def crossing(total, removed):
    result = bisect_left(removed, total)
    check(result < len(removed), "no zero endpoint")
    return result


def margins(documents, extra=None, reduce=False):
    vals = list(documents.values())
    n = len(vals)
    total = sum(map(sum, vals))
    real = prefix(map(sum, vals))
    linked = crossing(total, real)
    scores = {"file": real}
    if not reduce:
        pick = prefix(sum(max(0, x) for x in g) for g in vals)
        apart = (
            [sum(i) for i in zip(*(prefix(v) for v in zip(*vals, strict=True)), strict=True)]
            if n
            else [0]
        )
        check(
            all(a <= b <= c for a, b, c in zip(real, pick, apart, strict=True)), "bad relaxations"
        )
        scores.update(selective=pick, per_step=apart)
    if extra is not False:
        ranked = prefix(sum(g) for g in rearrange(documents))
        check(all(a <= b for a, b in zip(real, ranked, strict=True)), "bad anonymous curve")
        if not reduce:
            check(all(a <= b for a, b in zip(ranked, apart, strict=True)), "per-step bound")
        scores["month"] = ranked
        if extra is not None:
            refined = prefix(sum(g) for g in rearrange(documents, extra))
            check(
                all(a <= b <= c for a, b, c in zip(real, refined, ranked, strict=True)),
                "bad refinement",
            )
            scores["month_x"] = refined
    summary = dict(
        files=n,
        total2=total,
        initial="positive" if total > 0 else "nonpositive",
        mixed=sum(min(g) < 0 < max(g) for g in vals),
    )
    summary.update({key: crossing(total, q) for key, q in scores.items()})
    if "month" in scores:
        gap = linked - summary["month"]
        summary.update(
            gap=gap,
            width=ratio(gap, n),
            result="nonpositive" if total <= 0 else "separated" if gap > 0 else "tie",
        )
    return summary, scores


def measures(panel, screen, scope, rows):
    present = [r for r in rows if r["y"] is not None]
    absent = [r for r in rows if r["y"] is None]
    denominator = 2 * len(present)
    all_n = 2 * len(rows)
    for pair, (a, b) in PAIRS.items():
        left = sum(loss(r, a) for r in present)
        right = sum(loss(r, b) for r in present)
        missing = sum(abs(r[a] - r[b]) for r in absent)
        diff = left - right
        yield dict(
            panel=panel,
            screen=screen,
            scope=scope,
            pair=pair,
            scheduled=len(rows),
            scored=len(present),
            active=sum(r["active"] for r in rows),
            paired=sum(r["active"] for r in present),
            changed=sum(r[a] != r[b] for r in present),
            without2=left,
            with2=right,
            delta2=diff,
            mae_ref=ratio(left, denominator),
            mae_rule=ratio(right, denominator),
            gain=ratio(diff, denominator),
            missing_radius2=missing,
            lower=ratio(diff - missing, all_n),
            upper=ratio(diff + missing, all_n),
        )


def report_panel(panel, screen, rows, out, curves):
    groups = complete(rows)
    uses = [r for v in groups.values() for r in v]
    x = {d: v[0]["x"] for d, v in groups.items()}
    for scope, cases in [("calendar", rows), ("complete", uses)] + [
        (str(n), [r for r in rows if r["step"] == n]) for n in range(1, 4)
    ]:
        out["mae"].extend(measures(panel, screen, scope, cases))
    for pair in PAIRS:
        info = dict(panel=panel, screen=screen, pair=pair)
        active = by_file(rows, pair)
        entire, full = margins(active, False)
        calendar = sum(r["y"] is not None for r in rows)
        out["calendar"].append(dict(**info, scored=calendar, **entire))
        files = triple(groups, pair)
        data, sweep = margins(files, x)
        out["linked"].append(dict(**info, **data))
        twostep = margins(triple(groups, pair, (2, 3)), None, True)[0]
        out["later"].append(dict(**info, **twostep))
        if screen == "base":
            for suffix, summary, den, points in [
                ("calendar", entire, calendar, full),
                ("complete", data, 3 * len(files), sweep),
            ]:
                name = f"{panel}/{pair}/{suffix}.csv"
                curves[name] = table(
                    dict(
                        k=k,
                        uses=den,
                        **{
                            metric + "_gain2": summary["total2"] - line[k]
                            for metric, line in points.items()
                        },
                    )
                    for k in range(summary["files"] + 1)
                )
            years = sorted({r["day"][:4] for r in rows})
            counts = Counter(r["day"][:4] for r in rows)
            for yr in years:
                all_days = (ISO(str(int(yr) + 1) + "-01-01") - ISO(yr + "-01-01")).days
                part = counts[yr] != 3 * all_days
                sub = {d: v for d, v in files.items() if d[:4] == yr}
                out["years"].append(
                    dict(
                        **info,
                        year=yr,
                        partial=int(part),
                        scheduled=counts[yr],
                        **margins(sub, None, True)[0],
                    )
                )
                if pair == "direction":
                    keep = {d: v for d, v in files.items() if d[:4] != yr}
                    out["delete"].append(dict(**info, dropped=yr, **margins(keep, None, True)[0]))
    return groups


def aligned(primary, out):
    for us, be in [("N96", "B01"), ("N15", "B13"), ("N24", "B13")]:

        def key(rows):
            return tuple(r["target"] for r in rows)

        panels = [{key(v): v for v in primary[p].values()} for p in (us, be)]
        keys = panels[0].keys() & panels[1].keys()
        for p, rows in zip([us, be], panels, strict=True):
            window = PANELS[be if us == "N96" else us]
            for scope in ["window", "shared"]:
                allkeys = sorted(
                    k
                    for k in rows
                    if window[0] <= k[0] and k[-1] <= window[1] and (scope == "window" or k in keys)
                )
                docs = {rows[k][0]["day"]: rows[k] for k in allkeys}
                for pair in PAIRS:
                    summary = margins(triple(docs, pair), None, True)[0]
                    out["aligned"].append(
                        dict(
                            window=us + "-" + be,
                            panel=p,
                            scope=scope,
                            pair=pair,
                            gain=ratio(summary["total2"], 6 * len(docs)),
                            **summary,
                        )
                    )


def analyze(payload, root, y):
    out = defaultdict(list)
    primary = {}
    curves = {"CREDIT.txt": (CREDIT + "\n").encode()}
    for p in PANELS:
        for screen in screens(p):
            rows = grid(list(read_panel(payload[p + "-" + screen + ".csv"])), p, y)
            groups = report_panel(p, screen, rows, out, curves)
            if screen == "base":
                primary[p] = groups
    aligned(primary, out)
    for k, data in out.items():
        put(root / (k + ".csv"), data)
    dump(root / "curves.json", archive(root / "curves.zip", curves))
    return out
