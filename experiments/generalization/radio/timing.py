"""Forensic agreement by issue time, vector position and printed date.

This analysis has no access to DSD. Neither selection nor feature creation
depends on the results of the cross-archive match.
"""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from source import require, sha
from grid import read, export, save
from views import TABLES, DATES_AUDIT

CONTEXT = "922a5e0aa61fdd93fb89c5408e56a92642ec93abc5acf4e4da17e329a81a1b40"
FIELDS = {"flux": "start", "m": "class_start", "x": "class_start", "ap": "ap_start"}


def vector(r):
    return tuple(
        r[k] for k in ("start", "class_start", "ap_start", "unresolved_class_dates", *FIELDS)
    )


def side(kind, group):
    rows = group[kind]
    unique = {vector(q) for q in rows}
    return {
        kind + "_copies": sum(int(t["copies"]) for t in rows),
        kind + "_vectors": len(unique),
        kind + "_doc": min((r["doc"] for r in rows), default=""),
    }


def delta(a, b):
    if not a or not b:
        return ""
    return (date.fromisoformat(a) - date.fromisoformat(b)).days


def compare(a, b, k):
    left = a.get(k, "NA/NA/NA").split("/")
    r = b.get(k, "NA/NA/NA").split("/")
    days = delta(a.get(FIELDS[k]), b.get(FIELDS[k]))
    by_pos = [(u, v) for u, v in zip(left, r, strict=True) if "NA" not in (u, v)]
    by_date = (
        []
        if days == ""
        else [
            (x, r[j + days])
            for j, x in enumerate(left)
            if 0 <= j + days < 3 and "NA" not in (x, r[j + days])
        ]
    )
    summary = {
        k + "_shift": days,
        k + "_positions": len(by_pos),
        k + "_equal": sum(u == v for u, v in by_pos),
        k + "_same_dates": len(by_date),
        k + "_date_equal": sum(u == v for u, v in by_date),
        k + "_DAYPRE": a.get(k, ""),
        k + "_RSGA": b.get(k, ""),
    }
    return summary


def audit(grid, out):
    path = HERE / "data/context.csv"
    require(sha(path) == CONTEXT and sha(HERE / "timing.md") == DATES_AUDIT, "Audit inputs")
    require(sha(grid / "routes.csv") == TABLES["routes.csv"], "Schedule")
    groups = defaultdict(lambda: defaultdict(list))
    index = {}
    reports = []
    for row in read(path):
        k = row["doc"]
        require(k not in index, "Repeated report")
        index[k] = row
        groups[row["issued_utc"]][row["kind"]].append(row)
        if row["kind"] == "RSGA":
            reports.append(row)
    early = {}
    for t in read(grid / "routes.csv"):
        if t["lead"] == "72" and t["daily_doc"]:
            doc = index[t["daily_doc"]]
            key = doc["issued_utc"]
            require(
                key not in early
                and key < t["decision_utc"]
                and int(t["daily"]) == int(doc["flux"].split("/")[-1]),
                key,
            )
            early[key] = t
    panel = []
    exceptions = []
    for when, group in sorted(groups.items()):
        if not group["DAYPRE"]:
            continue
        t = dict(issued_utc=when, **side("DAYPRE", group), **side("RSGA", group))
        if not t["RSGA_vectors"]:
            status = "unmatched"
        elif t["DAYPRE_vectors"] > 1 or t["RSGA_vectors"] > 1:
            status = "ambiguous"
        else:
            status = ""
        a = group["DAYPRE"][0] if t["DAYPRE_vectors"] == 1 else {}
        b = group["RSGA"][0] if t["RSGA_vectors"] == 1 else {}
        for k in FIELDS:
            t.update(compare(a, b, k))
        if not status:
            status = (
                "no_dates" if t["flux_shift"] == "" else "shifted" if t["flux_shift"] else "aligned"
            )
        t["DAYPRE_start"] = a.get("start", "")
        t["RSGA_start"] = b.get("start", "")
        t["status"] = status
        t["third_day_at_72"] = int(when in early)
        # A visible discrepancy in examples prompted this additional count.
        t["minus100_first"] = int(
            t["flux_positions"] == 3
            and [
                int(v) - int(w)
                for v, w in zip(a["flux"].split("/"), b["flux"].split("/"), strict=True)
            ]
            == [-100, 0, 0]
        )
        panel.append(t)
        if when in early:
            r = early[when]
            exceptions.append(
                dict(
                    target_utc=r["target_utc"],
                    decision_utc=r["decision_utc"],
                    chosen_doc=r["daily_doc"],
                    value=r["daily"],
                    **t,
                )
            )
    require(len(early) == len(exceptions) == 24, "Rare early reports")
    rows = []
    for label, series in (
        ("all", panel),
        ("aligned", [r for r in panel if r["status"] == "aligned"]),
        ("shifted", [r for r in panel if r["status"] == "shifted"]),
        ("72h", exceptions),
    ):
        for field in FIELDS:
            count = lambda name: sum(r[field + "_" + name] for r in series)
            all3 = [t for t in series if t[field + "_positions"] == 3]
            dated = [t for t in series if t[field + "_same_dates"]]
            rows.append(
                dict(
                    sample=label,
                    field=field,
                    issues=len(series),
                    unmatched=sum(r["status"] == "unmatched" for r in series),
                    ambiguous=sum(r["status"] == "ambiguous" for r in series),
                    aligned=sum(r[field + "_shift"] == 0 for r in series),
                    shifted=sum(r[field + "_shift"] not in (0, "") for r in series),
                    comparable_all3=len(all3),
                    equal_all3=sum(r[field + "_equal"] == 3 for r in all3),
                    positions=count("positions"),
                    position_equal=count("equal"),
                    dated=len(dated),
                    all_overlap_equal=sum(
                        r[field + "_date_equal"] == r[field + "_same_dates"] for r in dated
                    ),
                    overlap=count("same_dates"),
                    overlap_equal=count("date_equal"),
                )
            )
    issues = [
        q
        for q in reports
        if not q["start"]
        or q["class_start"] != q["start"]
        or q["ap_start"] != q["start"]
        or any("NA" in q[k] for k in FIELDS)
    ]
    summary = dict(
        issues=Counter(q["status"] for q in panel),
        third_day_at_72=Counter(q["status"] for q in exceptions),
        reports=len(reports),
        report_only=sum(not t["DAYPRE"] for t in groups.values()),
        conflicting_or_incomplete=len(issues),
        minus100_first=sum(q["minus100_first"] for q in panel),
        group_shift=Counter(str(q["flux_shift"]) for q in panel if q["status"] == "shifted"),
        source=CONTEXT,
    )
    out.mkdir(parents=True, exist_ok=False)
    for name, data in [
        ("issues", panel),
        ("rare", exceptions),
        ("agreement", rows),
        ("headers", issues),
    ]:
        export(out / (name + ".csv"), data)
    save(out / "timing.json", summary)
    print(summary)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--grid", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    audit(args.grid, args.out)
