"""Response curves on the flare day and daily radio schedules."""

from collections import Counter
from itertools import combinations
from types import SimpleNamespace
from robust import np, write, save, need
from response import indices, curve, Problem, contrast
from spacewx.paired.models import issue, RADIO
from spacewx.paired.engine import Panel
from flare import Daily, NAMES, thresholds, attach, source


def days(dest, submissions=(), rate=5):
    data = source()
    names = NAMES.copy()
    for n, file in zip(["entry", "other"], submissions):
        attach(data, file)
        names.append(n)
    q = thresholds(data["panels"]["val"], len(names), rate)
    rows, summary, pairs = [], [], []
    for year in ("2025", "2026"):
        records = data["panels"][year]
        st = Daily(year, records, names, q)
        cal = st.calendar
        save(dest / (year + ".json"), dict(**cal.rules, q=q.tolist(), models=names))
        for n in names:
            orig = st.base[n]["event_leads"]
            restricted = {
                t: (d if t in orig or d["y"] == 0 else dict(d, y=None)) for t, d in records.items()
            }
            retained = Daily(year, restricted, names, q)
            need(retained.calendar.key == cal.key, "relabel changed files")
            keep = curve(cal, retained.obj[n]["hits"])
            hits = curve(cal, st.obj[n]["hits"])
            fp = curve(cal, st.obj[n]["false"], True)
            for k, (h, ids) in hits.items():
                left, lids = keep[k]
                false, fids = fp[k]
                r = st.detail(n, ids)
                need(
                    h == r["hits"]
                    and left == len(orig) - len(st.detail(n, lids)["lost"])
                    and false == st.detail(n, fids)["false"],
                    "flare replay",
                )
                rows.append(
                    dict(
                        year=year,
                        model=n,
                        cap=k,
                        hits=h,
                        retained_min=left,
                        false_at_min=r["false"],
                        max_false=false,
                        lost=" ".join(r["lost"]),
                        added=" ".join(r["gained"]),
                        ids=indices(ids),
                        retain_ids=indices(lids),
                        false_ids=indices(fids),
                    )
                )

            def first(path, threshold):
                return next((k for k, (v, _) in path.items() if v < threshold), "") if orig else ""

            summary.append(
                dict(
                    year=year,
                    model=n,
                    positive=st.known[1],
                    intact=len(orig),
                    first_net_drop=first(hits, len(orig)),
                    first_lost=first(keep, len(orig)),
                    zero=first(hits, 1),
                    all_original_lost=first(keep, 1),
                    avg_net_loss_one=round(sum(st.obj[n]["hits"].singles()) / cal.n, 7),
                    dates=" ".join(sorted(orig)),
                )
            )
        a = names[-1] if len(submissions) < 2 else "entry"
        b = "other" if len(submissions) == 2 else "latest"
        for key in ["hits", "false"]:
            obj = contrast(st.obj[a][key], st.obj[b][key])
            for hi in [False, True]:
                for k, (v, ids) in curve(cal, obj, hi).items():
                    x, y = [st.detail(n, ids) for n in [a, b]]
                    need(x[key] - y[key] == v, "paired day")
                    pairs.append(
                        dict(
                            year=year,
                            first=a,
                            second=b,
                            cap=k,
                            metric=key,
                            side="max" if hi else "min",
                            value=v,
                            hits_a=x["hits"],
                            hits_b=y["hits"],
                            false_a=x["false"],
                            false_b=y["false"],
                            ids=indices(ids),
                        )
                    )
    write(dest / "days.csv", rows)
    write(dest / "first.csv", summary)
    write(dest / "days_pairs.csv", pairs)


def radio(dest):
    # Complete three-lead issues only, retaining the released emergency value.
    panel = Panel("D6", issue("D6"))
    cal = SimpleNamespace(cap=len(panel.names) // 20, cuts=panel.cuts)
    save(
        dest / "radio_calendar.json",
        dict(
            step_h=24,
            cap=cal.cap,
            max_runs=2,
            reports=[(panel.slots[f], f) for f in panel.names],
            hash=panel.pin,
        ),
    )
    scale = 10**7
    size = len(panel.rows)
    obj = {}
    for m in RADIO:
        terms = Counter()
        gain = 0
        for _, t, h, (current, prior), _, prob in panel.rows:
            a, b, c = [round(abs(v - panel.obs[t]) * scale) for v in prob[m]]
            gain += a
            i = panel.index[current]
            terms[i,] += a - c
            if prior in panel.index:
                j = panel.index[prior]
                need(j < i, "prior")
                terms[j,] += a - b
                terms[j, i] -= a - b
        obj[m] = Problem(panel.names, gain, dict(terms))

    def replay(m, ids):
        lost = {panel.names[i] for i in ids}
        return sum(
            round(abs(p[m][2 if ks[0] in lost else int(ks[1] in lost)] - panel.obs[t]) * scale)
            for _, t, _, ks, _, p in panel.rows
        )

    rows = []
    for a, b in [(m, None) for m in RADIO] + list(combinations(RADIO, 2)):
        p = contrast(obj[a], obj[b]) if b else obj[a]
        for high in [False, True]:
            for k, (v, ids) in curve(cal, p, high).items():
                x = replay(a, ids)
                y = replay(b, ids) if b else 0
                need(x - y == v, "D6 replay")
                mae = lambda t: round(t / scale / size, 8)
                rows.append(
                    dict(
                        first=a,
                        second=b or "",
                        decisions=size,
                        cap=k,
                        side="max" if high else "min",
                        mae_a=mae(x),
                        mae_b=mae(y) if b else "",
                        value=mae(v),
                        ids=indices(ids),
                    )
                )
    write(dest / "radio.csv", rows)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True)
    days(a.out)
    radio(a.out)
