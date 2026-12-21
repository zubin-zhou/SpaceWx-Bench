"""Validate wire linkage, including every implied loss bound, by independent UTC joins."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import date, timedelta
from hashlib import sha256
import sys
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
E = HERE.parent
sys.path.insert(0, str(E / "seven"))
from check_inverse import solve, F, TRIALS, verify, table, need


def copied(folder):
    """Determine earliest and last by timestamp without the supplied selection flag."""
    all_versions = defaultdict(list)
    for r in table(HERE / "editions.csv"):
        if not r["ap1"]:
            continue
        all_versions[r["product"], r["issued_utc"][:10]].append(r)
    first = {}
    dated = {}
    for (pil, issue), rows in all_versions.items():
        time = lambda r: max(r["wmo_utc"], r["issued_utc"])
        rows.sort(key=time)
        by = [r for r in rows if time(r)[11:] <= "22:30:00Z" and time(r)[:10] == issue]
        # A next-day stamp does not qualify, even when its local hour is small.
        need([r for r in rows if time(r) <= issue + "T22:30:00Z"] == by, "Date comparison")
        for g, t in ((rows, rows[0]), (by, by[-1] if by else None)):
            if t is None:
                continue
            same = {tuple(z["ap" + str(j)] for j in [1, 2, 3]) for z in g if time(z) == time(t)}
            need(len(same) == 1, "Conflicting tie")
        for j in (1, 2, 3):
            tag = "ap" + str(j)
            first[pil, issue, j] = (int(rows[0][tag]), int(bool(by)))
            if pil == "DAYPRE" and by:
                for choice, r in (("first", by[0]), ("latest", by[-1])):
                    dated[choice, issue, j] = (int(r[tag]), int(r["issued_utc"][11:13]) < 21)
    earlier = {}
    for r in table(E / "dispatch/data/noaa.csv"):
        if r["state"] == "ok":
            for j in (1, 2, 3):
                earlier["daypre" if r["source"] == "daypre" else "RSGA", r["nominal"], j] = int(
                    r["day" + str(j)]
                )
    seen = set()
    for r in table(folder / "agreement.csv"):
        k = r["period"], r["product"], r["other"], int(r["lag"])
        need(k not in seen, "Duplicate group")
        seen.add(k)
        start = {"2013-19": 2013, "2020-22": 2020, "2023-25": 2023, "2026": 2026}[k[0]]
        end = {2013: 2020, 2020: 2023, 2023: 2026, 2026: 2027}[start]
        n = (min(date(end, 1, 1), date(2026, 10, 1)) - date(start, 1, 1)).days
        totals = Counter()
        for i in range(n):
            d = str(date(start, 1, 1) + timedelta(days=i - k[3]))
            a = first.get((k[1], d, k[3]))
            b = earlier.get((k[2], d, k[3]))
            if a is None:
                totals["neither" if b is None else "archive"] += 1
            elif b is None:
                totals["IEM"] += 1
            else:
                totals["agree" if a[0] == b else "different"] += 1
        verify(
            r,
            dict(
                schedule=n,
                **{c: totals[c] for c in ("IEM", "archive", "agree", "different", "neither")},
            ),
        )
    need(len(seen) == 48, "Comparison count")
    return first, dated, earlier


def endpoints(folder, first, dated, earlier):
    schedule = defaultdict(dict)
    daily = {}
    sky = {}
    for panel in ("data", "data-2026"):
        root = E / "kp" / panel
        for r in table(root / "updates.csv"):
            if r["issued_utc"]:
                schedule[r["target_utc"][:10], int(r["cycle"])][r["target_utc"]] = (
                    max(r["issued_utc"], r["scheduled_utc"]),
                    int(r["kp_thirds"]),
                )
        for r in table(root / "observations.csv"):
            sky[r["target_utc"]] = int(r["kp_thirds"])
    results = {
        (r["target"], r["product"], int(r["lag"])): r for r in table(folder / "wire_paths.csv")
    }
    need(len(results) == len(table(folder / "wire_paths.csv")), "Duplicate wire path")
    summaries = defaultdict(list)
    groups = defaultdict(list)
    for report in table(E / "seven/evening.csv"):
        d = report["target_date"]
        j = int(report["days"])
        issue = str(date.fromisoformat(d) - timedelta(days=j))
        cap = issue + "T22:30:00Z"
        raw = [d + f"T{k:02d}:00:00Z" for k in range(0, 24, 3)]
        y = np.array([sky[t] for t in raw])
        key = "2026" if d.startswith("2026") else "2023-25"
        eligible = [
            c
            for c in range(4)
            if all(t in schedule[d, c] and schedule[d, c][t][0] <= cap for t in raw)
        ]
        slot = -1 if not eligible else [1, 2, 4, 5][max(eligible)]
        baseline = np.array([6 if not eligible else schedule[d, max(eligible)][t][1] for t in raw])
        base = int(abs(y - baseline).sum())
        present = bool(report["issued_utc"])
        met = int(present and report["issued_utc"] <= cap)
        loss = derived = None
        if present:
            values = [int(report[f"kp_{i:02d}"]) for i in range(0, 24, 3)]
            loss = int(abs(y - values).sum())
            derived = int(sum(F[k] for k in values) / 8 + 0.5)
            need(derived == int(report["daily_ap"]), "Conversion")
        before = earlier.get(("daypre", issue, j))
        field = "new" if before is None else "seen"
        cache = {}

        def stats(a):
            if a not in cache:
                sol = {k: int(v) for k, v in solve(y, a).items()}
                sign = 1 if base < sol["lo"] else (-1 if base > sol["hi"] else 0)
                sol.update(ordered=sign, margin=max(0, sol["lo"] - base, base - sol["hi"]))
                if present:
                    sol.update(
                        observed=loss,
                        implied=derived,
                        coherent=int(a == derived),
                        contained=int(sol["lo"] <= loss <= sol["hi"]),
                        false=int((loss - base) * sign <= 0 and sign != 0),
                    )
                TRIALS["independent_bounds"] += 1
                cache[a] = sol
            return cache[a]

        for pil in ("DAYPRE", "DAYDSF"):
            if (pil, issue, j) not in first:
                continue
            a, ready = first[pil, issue, j]
            res = results.pop((d, pil, j))
            facts = dict(
                period=key,
                field=field,
                issue=issue,
                daily=a,
                daypre=before if before is not None else "",
                present=int(present),
                proxy_ready=ready,
                path_ready=met,
                base=base,
                base_slot=slot,
                **stats(a),
            )
            verify(res, facts)
            for tag, measure in (
                ("low", "lo"),
                ("high", "hi"),
                ("low_alarm", "alarm_lo"),
                ("high_alarm", "alarm_hi"),
            ):
                witness = [int(k) for k in res[tag + "_path"].split()]
                need(len(witness) == 8 and min(witness) >= 0 and max(witness) <= 27, "Lattice")
                need((sum(F[k] for k in witness) + 4) // 8 == a, "Ap mismatch")
                cost = (
                    sum(k >= 15 for k in witness) if "alarm" in tag else int(abs(y - witness).sum())
                )
                need(cost == facts[measure], "Infeasible endpoint")
                TRIALS["witnesses"] += 1
            summaries[pil, key, str(j), field, str(int(present))].append(facts)
        for choice in ("first", "latest"):
            result = dated.get((choice, issue, j))
            row = dict(
                base=base,
                key=key,
                issue=issue,
                delta=loss - base if met else 0,
                missing=not present,
                high=sum(max(int(v), 27 - int(v)) for v in y),
            )
            if result:
                a, early = result
                row.update(daily=a, early=early, **stats(a))
                for period in ("all", key):
                    for f in ("all", field):
                        groups[choice, period, f, "available" if present else "gap"].append(row)
                        if met:
                            groups[choice, period, f, "timely"].append(row)
            daily[choice, d, j] = row
    need(not results and len(daily) == 8214, "Incomplete wire mapping")
    for match in table(folder / "wire_bounds.csv"):
        e = summaries.pop(tuple(match[k] for k in ("product", "period", "lag", "field", "present")))
        counts = aggregate(e)
        counts["by_2230"] = sum(q["proxy_ready"] for q in e)
        if match["field"] == "seen":
            counts["same_ap"] = sum(q["daypre"] == q["daily"] for q in e)
        verify(match, counts)
    for match in table(folder / "selection.csv"):
        e = groups.pop(tuple(match[k] for k in ("choice", "period", "field", "scope")))
        counts = aggregate(e)
        counts.update(
            early=sum(q["early"] for q in e),
            zero=sum(q["daily"] == 0 for q in e),
            issues=len(set(q["issue"] for q in e)),
        )
        if match["scope"] != "gap":
            counts.update(
                reversed=sum((q["observed"] - q["base"]) * q["ordered"] < 0 for q in e),
                contradicted_files=len(set(q["issue"] for q in e if q["false"])),
            )
        verify(match, counts)
    need(not summaries and not groups, "Incomplete group outputs")
    return daily


def aggregate(e):
    counts = dict(
        n=len(e),
        better=sum(q["ordered"] < 0 for q in e),
        worse=sum(q["ordered"] > 0 for q in e),
        large=sum(q["margin"] > 8 for q in e),
        box=sum(not q["box_lo"] <= q["base"] <= q["box_hi"] for q in e),
    )
    if "coherent" in e[0]:
        counts.update({k: sum(q[k] for q in e) for k in ("coherent", "contained", "false")})
    return counts


def budgets(root, daily):
    items = {
        (
            r["choice"],
            r["period"],
            r["recovery"],
            int(r["allow_nonarrival"]),
            int(r["unrestricted_files"]),
        ): r
        for r in table(root / "recovery.csv")
    }
    need(len(items) == len(table(root / "recovery.csv")), "Repeated policy result")
    for choice in ("first", "latest"):
        for yr in ("2023-25", "2026"):
            rows = [r for (k, d, j), r in daily.items() if k == choice and r["key"] == yr]
            fixed = sum(r["delta"] for r in rows)
            for scope in ("all", "linked"):
                changes = defaultdict(list)
                for q in rows:
                    if not q["missing"] or ("daily" not in q and scope == "linked"):
                        continue
                    b = q["base"]
                    changes[q["issue"]].append(
                        [q.get("lo", 0) - b, q.get("hi", q["high"]) - b, -b, q["high"] - b]
                    )
                for optional in (0, 1):
                    dp = np.array([[fixed, -fixed]], dtype="int64")
                    for file in changes.values():
                        lo, hi, u, v = np.sum(file, axis=0)
                        legal = np.array([lo, -hi])
                        if optional:
                            legal = np.minimum(legal, 0)
                        next_ = np.vstack([dp, dp[-1]]) + legal
                        next_[1:] = np.minimum(next_[1:], dp + [u, -v])
                        dp = next_
                    scale = 24 * len(rows)
                    for b, (x, z) in enumerate(dp):
                        key = choice, yr, scope, optional, b
                        verify(
                            items.pop(key),
                            dict(
                                days=len(rows),
                                files=len(changes),
                                gaps=sum(map(len, changes.values())),
                                scale=scale,
                                original=fixed / scale,
                                lower_sum=x,
                                upper_sum=-z,
                                lower=x / scale,
                                upper=-z / scale,
                            ),
                        )
                        TRIALS["budgets"] += 1
    need(not items, "Extra budget")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("tables", type=Path)
    p.add_argument("audit", type=Path)
    a = p.parse_args()
    records = endpoints(a.tables, *copied(a.tables))
    budgets(a.tables, records)
    report = dict(
        status="passed",
        checks=dict(TRIALS),
        files={f.name: sha256(f.read_bytes()).hexdigest() for f in sorted(a.tables.glob("*.csv"))},
    )
    with a.audit.open("x", encoding="utf8", newline="\n") as f:
        f.write(json.dumps(report, indent=2) + "\n")
    print(report["checks"])
