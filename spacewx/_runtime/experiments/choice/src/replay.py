"""Replay the six services, optionally with the histogram entrant, under one missing list. NumPy only."""

import argparse
from pathlib import Path

from common import HERE, load, need, np, read, save, sha, write
from metrics import alert_fields, outcomes, panel, position, runs, scores


def table(d, q, mask):
    b, den, v = scores(d, mask)
    z = alert_fields(d, v, q)
    w = alert_fields(d, v, q, combined=True)
    rows = []
    for j, m in enumerate(d.models):
        rows.append(
            dict(
                model=m,
                brier_x1000=b[j] / den,
                brier_rank=int(1 + np.sum(b < b[j])),
                events=z.n,
                timely24=int(z.hit[0, :, j].sum()),
                timely48=int(z.hit[1, :, j].sum()),
                either=int(w.hit[0, :, j].sum()),
                missed_decisions=int(z.miss[:, j].sum()),
                false_runs=int(z.alarms[:, j].sum()),
                false_hours=int(z.hours[:, j].sum()),
                cost3=int(z.cost[:, j].sum()),
                merged_false_runs=int(w.alarms[0, j]),
                merged_false_h=int(w.hours[0, j]),
            )
        )
    return rows, z


def replay(folder, name, case, indices=None, out=None, seventh=False):
    bank = folder / "bank"
    tab = folder / "results"
    seal = load(tab / "seal.json")
    need(sha(bank / "pins.json") == seal["pins"], "bank changed")
    menu = load(tab / ("seventh_lists.json" if seventh else "lists.json"))
    need(name in menu, "unknown panel. Options: " + ", ".join(menu))
    if indices is not None:
        case = "custom"
        mask = sorted(indices)
    else:
        if case is None:
            case = "switch" if "switch" in menu[name] else "nominal"
        need(case in menu[name], "unavailable case. Options: " + ", ".join(menu[name]))
        mask = menu[name][case]
    d = outcomes(panel(bank, name))
    need(
        len(set(mask)) == len(mask) and all(0 <= i < d.n for i in mask),
        f"Use distinct panel indices from 0 through {d.n - 1}",
    )
    pos = position(d, mask)
    q = np.asarray(seal[name.split("-")[0]]["thresholds"]["5"])
    if seventh:
        from seventh import add

        add(d)
        q = np.asarray(load(tab / "seventh.json")[name.split("-")[0]]["thresholds"])
    first, full = table(d, q, [])
    scores0, after = table(d, q, mask)
    k = runs(d, set(mask))
    inside = k <= 2 and len(mask) <= d.cap
    print(
        name,
        case,
        "| lost",
        len(mask),
        "of",
        d.n,
        "| strict runs",
        k,
        "| inside 5% / 2 runs",
        inside,
    )
    print("Brier x1000, lower is better. Timely, false starts (FA) and hours (h) merge both leads.")
    print("service    Brier before -> after    timely before -> after     FA      h")
    for a, b in zip(first, scores0):
        print(
            f"{b['model']:10} {a['brier_x1000']:10.4f} -> {b['brier_x1000']:8.4f} {a['either']:9} -> {b['either']:3}/{b['events']:<3} {b['merged_false_runs']:6} {b['merged_false_h']:6}"
        )
    if out:
        out.mkdir(exist_ok=False, parents=True)
        write(
            out / "services.csv",
            [dict(state=k, **v) for k, g in [("nominal", first), ("replay", scores0)] for v in g],
        )
        metadata = [r for r in read(folder / "data/clocks.csv") if r["panel"] == name]
        need([r["file"] for r in metadata] == list(d.files), "file metadata")
        write(
            out / "files.csv", (dict(**r, removed=int(i in mask)) for i, r in enumerate(metadata))
        )

        def forecasts():
            for i, (issue, target) in enumerate(zip(d.issue, d.target)):
                j = int(pos[i])
                lead = int(d.lead[i])
                col = lead // 24 - 1
                winner = d.ids[i, j] if j < 4 else -1
                r = dict(
                    issue_utc=issue,
                    target_utc=target,
                    lead_h=lead,
                    kp_thirds=int(d.kp[i]),
                    chain=" ".join(str(n) for n in d.ids[i] if n >= 0),
                    selected=int(winner) if winner >= 0 else "fallback",
                    changed_input=int(j > 0),
                )
                for t, label in enumerate(d.models):
                    r[label + "_before"] = d.p[i, 0, t]
                    r[label + "_after"] = d.p[i, j, t]
                    r[label + "_cutoff"] = q[col, t]
                    r[label + "_before_alert"] = int(d.p[i, 0, t] > q[col, t])
                    r[label + "_alert"] = int(d.p[i, j, t] > q[col, t])
                yield r

        write(out / "targets.csv", forecasts())
        events = []
        for j, g in enumerate(after.events):
            for i, m in enumerate(d.models):
                for h in [0, 1]:

                    def lead_time(a):
                        hours = a.first[h, j, i]
                        return "" if hours == -10000 else int(hours)

                    events.append(
                        dict(
                            onset=d.target[g[0]],
                            last_positive=d.target[g[-1]],
                            model=m,
                            lead_h=24 * (h + 1),
                            peak_kp_thirds=d.kp[g].max(),
                            before_h=lead_time(full),
                            after_h=lead_time(after),
                            before_timely=int(full.hit[h, j, i]),
                            after_timely=int(after.hit[h, j, i]),
                        )
                    )
        if events:
            write(out / "events.csv", events)
        save(
            out / "run.json",
            dict(
                panel=name,
                case=case,
                lost=mask,
                files=d.n,
                cap=d.cap,
                runs=k,
                inside=inside,
                thresholds=q.tolist(),
                seal=sha(tab / ("seventh.json" if seventh else "seal.json")),
                roster=d.models,
            ),
        )
    return scores0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--panel", default="fixed-year25")
    p.add_argument("--seventh", action="store_true", help="Also include the histogram entrant")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--case", help="See --list. Default: switch when available, otherwise nominal.")
    g.add_argument(
        "--lost", type=int, nargs="*", help="Zero-based file indices for this panel only"
    )
    p.add_argument("--list", action="store_true", help="List all valid panels and cases")
    p.add_argument(
        "--out", type=Path, help="Create a fresh directory for decisions, targets, files and events"
    )
    a = p.parse_args()
    if a.list:
        for n, v in load(
            HERE / "results" / ("seventh_lists.json" if a.seventh else "lists.json")
        ).items():
            print(n, ", ".join(v))
    else:
        try:
            replay(HERE, a.panel, a.case, a.lost, a.out, a.seventh)
        except (ValueError, OSError) as e:
            p.error(str(e))
