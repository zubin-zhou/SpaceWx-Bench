"""Cross-check the input comparisons and the Native fallback diagnostic.
For the calibrated Always Native comparison, run analysis/audit.py warnings.

Usage: python reconcile.py CHECKOUT R1_OUTPUT [--csv NEW_FILE]
Use the paper's pinned checkout, Python 3.11 and NumPy 2.2.6. First run
python experiments/forecast-audit/run.py R1 --out R1_OUTPUT from CHECKOUT.
This check reads the frozen schedules and option predictions. It reconstructs
events and notice times without using the benchmark's event scoring code.
"""
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
import argparse
import csv
import sys


def rows(path):
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def contrasts(exp):
    data = rows(exp / "comparisons/matrix.csv")
    for r in data:
        for model in ("ridge", "tree"):
            delta = float(r[model + "_min"]) - float(r[model + "_full"])
            assert abs(delta - float(r["info_" + model + "_gain"])) < 1e-10
    latency = rows(exp / "comparisons/external/latency.csv")
    assert [sum(int(r[x]) for r in latency) for x in
            ("shared", "r1_change", "r2_change", "both")] == [1192, 263, 64, 17]
    signs = Counter((float(r["info_ridge_gain"]) > 0, float(r["info_tree_gain"]) > 0)
                    for r in data)
    assert all(float(r[k]) != 0 for r in data for k in ("info_ridge_gain", "info_tree_gain"))
    assert signs == {(True, True): 7, (False, True): 2,
                     (True, False): 3, (False, False): 1}
    mixed = [(r["task"], r["panel"]) for r in data
             if float(r["info_ridge_gain"]) * float(r["info_tree_gain"]) < 0]
    assert Counter(k for k, _ in mixed) == {"D1": 1, "D3": 1, "D4": 2, "D5": 1}
    print("Table 15 | both improve 7, opposite 5, both worsen 1", mixed)
    windows = {(r["task"], r["model"]): r for r in rows(exp / "comparisons/windows.csv")
               if r["contrast"] == "restore_freshness_18" and r["year"] == "all"}
    for task, expected in [("D1", (.019, .011)), ("D2", (.930, .882))]:
        values = [windows[task, name] for name in ("ridge", "tree")]
        gains = tuple(round(float(v["before"]) - float(v["after"]), 3) for v in values)
        assert gains == expected
        if task == "D2":
            start, alternative = [float(v["before"]) for v in values]
            assert round(start, 3) == 23.403 and round(start - alternative, 3) == .552
            print("Input window check: D2 from %.3f, fresher ridge %.3f, tree on old inputs %.3f"
                  % (start, gains[0], start - alternative))


def stamp(s):
    return datetime.fromisoformat(str(s))


def audit(exp, run):
    sys.path.insert(0, str(exp / "choice/src"))
    import entrant
    models = ("native", "latest", "both")
    predictions = {m: entrant.issue(run / (m + ".csv"))[0] for m in models}
    records = run / "results"
    cuts = {r["model"]: r for r in rows(records / "r1_cuts.csv") if r["cap"] == "5"}
    stored = [r for r in rows(records / "r1_events.csv") if r["scenario"] == "available"]
    saved = {r["onset"]: r for r in stored}
    assert len(saved) == len(stored) == 104
    ledger = []
    for i, year in enumerate(("2025", "2026"), 1):
        obs = rows(exp / "kp" / ("data" if i == 1 else "data-2026") / "observations.csv")
        values = {r["target_utc"]: int(r["kp_thirds"]) for r in obs}
        assert len(values) == len(obs)
        d = predictions["native"][i]
        targets = list(map(str, d.target[:d.t]))
        assert targets == list(d.target[d.t:]) and len(targets) == (2656 if i == 1 else 2168)
        assert all(stamp(b) - stamp(a) == timedelta(hours=3) for a,b in zip(targets,targets[1:]))
        positive = [values[t] >= 15 for t in targets]
        assert not positive[0] and not positive[-1]
        starts = [k for k, pos in enumerate(positive) if pos and not positive[k-1]]
        assert len(starts) == (64 if i == 1 else 40)

        alerts = {}
        false = {}
        for m in models:
            a = predictions[m][i]
            assert (a.ids == d.ids).all() and (a.target == d.target).all()
            triggered = [j for j, lead in enumerate(a.lead)
                         if a.p[j, 0, -1] > float(cuts[m]["q" + str(int(lead))])]
            alerts[m] = {}
            for j in triggered:
                alerts[m].setdefault(j % d.t, []).append(j)
            false[m] = 3 * sum(not positive[k] for k in alerts[m])
        assert list(false.values()) == ([210, 492, 432] if i == 1 else [123, 321, 324])
        for k in starts:
            end = k + 1
            while positive[end]:
                end += 1
            onset = targets[k]
            ref = saved[onset]
            assert int(ref["bins"]) == end-k and ref["year"] == year
            notice = {}
            for m in models:
                calls = [j for u in range(k, end) for j in alerts[m].get(u, [])
                         if stamp(d.issue[j]) <= stamp(onset) - timedelta(hours=12)]
                notice[m] = max((int((stamp(onset) - stamp(d.issue[j])).total_seconds()/3600)
                                 for j in calls), default=0)
                assert notice[m] == int(ref[m]), (onset, m)
                if m == "latest":
                    eligible = any(d.ids[j, 0] >= 0 for j in calls)
            n, b, c = (notice[m] > 0 for m in models)
            status = {(False, True): "gained", (True, False): "lost",
                      (True, True): "retained", (False, False): "neither"}[n, c]
            ledger.append(dict(onset_utc=onset, bins=end-k, native_notice_h=notice["native"],
                               bulletin_notice_h=notice["latest"], combined_notice_h=notice["both"],
                               combined_vs_native=status, bulletin_hit=int(b),
                               bulletin_hit_with_eligible_outlook=int(eligible)))
        ids = [r for r in rows(exp / "unified/matrix/out/files.csv")
               if r["task"] == "KP" and r["period"] == year]
        assert [r["file"] for r in ids] == list(d.files)
        missing = next(r["gap_ids"] for r in rows(exp / "findings/archive.csv")
                       if r["task"] == "R1" and r["year"] == year)
        gaps = sorted(map(int, missing.split()))
        runs = 1 + sum(stamp(d.slots[j]) - stamp(d.slots[k]) != timedelta(hours=12)
                       for k,j in zip(gaps, gaps[1:]))
        assert (len(gaps), runs) == ((27, 9) if i == 1 else (5, 4))
        print(year, "IEM unmatched slots / runs", len(gaps), runs)
    assert len(ledger) == len(saved)
    for period in ("2025", "2026", ""):
        subset = [r for r in ledger if r["onset_utc"].startswith(period)]
        counts = Counter(r["combined_vs_native"] for r in subset)
        extra = [r for r in subset if r["combined_vs_native"] == "gained"]
        overlap = sum(r["bulletin_hit"] for r in extra)
        actual = sum(r["bulletin_hit_with_eligible_outlook"] for r in extra)
        print(period or "Both", dict(counts), "Bulletin overlap", overlap,
              "using eligible issues", actual)
        if not period:
            assert counts == {"gained":18, "lost":8, "retained":3, "neither":75}
            assert actual == overlap == 17
        elif period == "2025":
            assert counts["gained"] == 12 and counts["lost"] == 6 and actual == overlap == 12
        else:
            assert counts["gained"] == 6 and counts["lost"] == 2 and actual == overlap == 5
    return ledger


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use Python without -O.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("r1_output", type=Path)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    experiments = args.checkout.resolve() / "experiments"
    contrasts(experiments)
    events = audit(experiments, args.r1_output.resolve())
    if args.csv:
        with args.csv.open("x", encoding="utf8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(events[0]))
            w.writeheader()
            w.writerows(events)
