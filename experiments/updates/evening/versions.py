"""Sensitivity to which WMO copy supplies an aggregate by a deadline, on the full calendar."""

from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from calendar_x import ROOT, chosen, FORECASTS, verify, write, need
from linkage import paths

sys.path.insert(0, str(ROOT.parent / "seven"))
from inverse import decisions, sensitivity
from timeline import outcomes


def plan():
    verify(FORECASTS)
    forecast = decisions()
    selected = []
    for latest in (False, True):
        pool = {r["nominal_utc"][:10]: r for r in chosen("ap", latest) if r["product"] == "DAYPRE"}
        for q in forecast:
            r = pool.get(q["issue"])
            if not r or max(r["issued_utc"], r["wmo_utc"]) > q["issue"] + "T22:30:00Z":
                continue
            prior = q["refs"].get("daypre")
            selected.append(
                (
                    q,
                    dict(
                        product="DAYPRE",
                        period=q["period"],
                        issue=q["issue"],
                        target=q["target"],
                        lag=q["lag"],
                        field="new" if prior is None else "seen",
                        present=int(q["found"]),
                        proxy_ready=1,
                        path_ready=int(q["timely"]),
                        daypre=None if prior is None else prior[0],
                        daily=int(r["ap" + str(q["lag"])]),
                        base_slot=q["base_slot"],
                        choice="latest" if latest else "first",
                        member=r["member"],
                        identifier=r["sha256"],
                        early=int(r["issued_utc"][11:13]) < 21,
                    ),
                )
            )
    return forecast, selected


def service(full, results):
    y, _ = outcomes()
    known = {}
    for r in results:
        key = (r["choice"], r["target"], r["lag"])
        need(key not in known, "One proxy per policy and target")
        known[key] = r
    for period in ("2023-25", "2026"):
        for choice in ("first", "latest"):
            for recover in ("linked", "all"):
                selected = []
                for q in full:
                    if q["period"] != period:
                        continue
                    target = y[q["day"]]
                    base = int(abs(target - q["base"]).sum())
                    current = int(abs(target - q["evening"]).sum()) - base if q["timely"] else 0
                    row = dict(issue=q["issue"], current_gap=current)
                    if not q["found"]:
                        item = known.get((choice, q["target"], q["lag"]))
                        high = sum(max(int(a), 27 - int(a)) for a in target)
                        if item:
                            row["change"] = (
                                item["lo"] - base,
                                item["hi"] - base,
                                -base,
                                high - base,
                            )
                        elif recover == "all":
                            row["change"] = (-base, high - base, -base, high - base)
                    selected.append(row)
                yield from sensitivity(
                    selected, dict(period=period, choice=choice, recovery=recover)
                )


def summaries(rows):
    groups = defaultdict(list)
    for r in rows:
        for k in ("all", r["period"]):
            for f in ("all", r["field"]):
                groups[r["choice"], k, f, "available" if r["present"] else "gap"].append(r)
                if r["present"] and r["path_ready"]:
                    groups[r["choice"], k, f, "timely"].append(r)
    for (choice, k, f, scope), vals in sorted(groups.items()):
        r = dict(
            choice=choice,
            period=k,
            field=f,
            scope=scope,
            n=len(vals),
            issues=len({v["issue"] for v in vals}),
            early=sum(v["early"] for v in vals),
            zero=sum(v["daily"] == 0 for v in vals),
            better=sum(v["ordered"] < 0 for v in vals),
            worse=sum(v["ordered"] > 0 for v in vals),
            box=sum(v["box_lo"] > v["base"] or v["box_hi"] < v["base"] for v in vals),
            large=sum(v["margin"] > 8 for v in vals),
        )
        if scope != "gap":
            r.update({j: sum(v[j] for v in vals) for j in ("coherent", "contained", "false")})
            r["reversed"] = sum(v["false"] and v["observed"] != v["base"] for v in vals)
            r["contradicted_files"] = len({v["issue"] for v in vals if v["false"]})
        yield r


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    full, selected = plan()
    serial = [v for _, v in selected]
    digest = sha256(json.dumps(serial, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    print("Proxy selections before verification", len(serial), digest, flush=True)
    a.out.mkdir(parents=True, exist_ok=True)
    rows = paths(selected)
    write(a.out / "selection.csv", list(summaries(rows)))
    write(a.out / "recovery.csv", list(service(full, rows)))
