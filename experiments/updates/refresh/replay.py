"""Recreate results offline in an empty destination. Use --demo for the standard-library task."""

import argparse
import csv
import math
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from acquire import need, sha, read, save


def verify_files(root, files):
    for key, entry in files.items():
        p = root / key
        need(
            p.is_file() and p.resolve().is_relative_to(root.resolve()) and not p.is_symlink(),
            "Unsafe file " + key,
        )
        need(sha(p) == entry, "Edited file " + key)


def entries(path):
    with path.open("r", encoding="ascii", newline="") as f:
        for row in csv.DictReader(f, strict=True):
            yield row


def key(r, cols):
    return tuple(r[k] for k in cols.split())


def compare_entry(src, entry, extras):
    # The starter must exactly recover 846 shared decisions. Recheck native
    # scores and the two participant statistics against their published rows.
    need(sha(entry / "decisions.csv") == sha(src / "policies/reference.csv"), "Starter mismatch")
    s = "period old new learner task"
    scores = {
        key(r, s): r for r in entries(src / "policies/policies.csv") if r["policy"] == "state"
    }
    count = 0
    for r in entries(entry / "evaluation/scores.csv"):
        r["period"] = r["start"] if r["start"] == r["last"] else r["start"] + "-" + r["last"]
        ref = scores[key(r, s)]
        need(
            r["n"] == ref["n"]
            and all(
                math.isclose(float(r[k]), float(ref[k]), rel_tol=2.0e-10, abs_tol=2.0e-11)
                for k in ("score", "p_D")
            ),
            "Incorrect example score",
        )
        count += 1
    need(count == 1728, "Demo score count")
    lookup = {key(r, s + " policy"): r for r in entries(src / "policies/policies.csv")}
    deltas = {
        key(r, s + " second"): r
        for r in entries(src / "policies/comparisons.csv")
        if r["first"] == "state"
    }
    total = 0
    for r in entries(extras / "aligned/contrasts.csv"):
        ref = lookup[key(r, s + " baseline")]
        need(
            r["score"] == scores[key(r, s)]["score"] and r["reference"] == ref["score"],
            "Unmatched participant",
        )
        if r["baseline"] == "state":
            need(
                r["delta"] == "0"
                and not r["low"]
                and not r["high"]
                and r["decisions_different"] == "0",
                "Null contrast",
            )
        else:
            row = deltas[key(r, s + " baseline")]
            need(
                r["decisions_different"] == row["affected"]
                and key(r, "delta blocks low high annual year_low year_high delete_min delete_max")
                == key(
                    row, "delta blocks low high annual year_low year_high delete_min delete_max"
                ),
                "Participant contrast",
            )
        total += 1
    need(total == 9540, "Contrast count")
    for k in ("components", "margins"):
        a = [
            dict(r, policy="submission")
            for r in entries(src / "frontier" / (k + ".csv"))
            if r["policy"] == "state"
        ]
        b = list(entries(extras / "criterion" / (k + ".csv")))
        need(a == b and len(a) > 0, "Participant criterion " + k)
    return count, total


def execute(out, quick=False, strict=False, source=ROOT, freeze=True, alternate=None):
    out = out.resolve()
    src = source.resolve()
    data = alternate if alternate is not None else src / "data"
    metadata = read(src / "freeze.json") if freeze else None
    if freeze:
        verify_files(src, metadata["files"])
        need(sha(data / "panel/summary.json") == metadata["panel"], "Reference")
    out.mkdir(exist_ok=False, parents=True)

    def step(name, *args, library=False):
        flags = "-IBS" if library else "-B"
        env = dict(
            os.environ,
            PYTHONDONTWRITEBYTECODE="1",
            OPENBLAS_NUM_THREADS="1",
            OMP_NUM_THREADS="1",
            NUMEXPR_NUM_THREADS="1",
            MKL_NUM_THREADS="1",
        )
        print("Running", name, flush=True)
        subprocess.run(
            [sys.executable, flags, str(src / (name + ".py")), *map(str, args)], env=env, check=True
        )

    demo = out / "starter"
    step("play", demo, "--data", data, library=True)
    step(
        "tests",
        out / "test-fixtures",
        "--data",
        data,
        *([] if quick else ["--numeric"]),
        library=quick,
    )
    step("audit_choice", data / "panel", data / "policy", out / "policy.json", library=True)
    receipt = read(demo / "receipt.json")
    checked = dict(
        decisions=receipt["rows"],
        tests=len(read(out / "test-fixtures/passed.json")),
        views=read(out / "policy.json")["masked_folds"],
    )
    if freeze:
        need(receipt["decisions"] == metadata["starter"], "Different starter decisions")
    if quick:
        save(out / "demo.json", checked)
        print("Offline example", checked)
        return
    tables = out / "tables"
    step("report", data / "panel", tables / "metrics")
    step("risk", data / "panel", data / "policy", tables / "policies")
    for code, topic in (
        ("switch", "diagnostics"),
        ("resistance", "resilience"),
        ("cross", "transfer"),
        ("families", "families"),
    ):
        step(code, data / topic, tables / topic)
    step("frontier", tables / "frontier", "--data", data)
    step("compare", demo / "decisions.csv", out / "aligned", "--data", data)
    step("frontier", out / "criterion", "--data", data, "--submission", demo / "decisions.csv")
    counts = compare_entry(tables, demo, out)
    step(
        "audit_tables",
        "--data",
        data / "panel",
        "--policy",
        data / "policy",
        "--extra",
        data / "diagnostics",
        "--resilience",
        data / "resilience",
        "--results",
        tables,
        "--out",
        out / "core.json",
    )
    step("audit_supplement", data, tables, out / "additional.json")
    files = {
        p.relative_to(tables).as_posix(): sha(p) for p in sorted(tables.glob("*/*")) if p.is_file()
    }
    n = sum(sum(1 for r in entries(tables / k)) for k in files if k.endswith(".csv"))
    a, b = [read(out / p)["checked"] for p in ("core.json", "additional.json")]
    checked.update(
        checked_rows=a["unique_rows"] + b["unique_rows"],
        numeric_and_key_fields=a["fields"] + b["fields"],
        scored=counts[0],
        contrasts=counts[1],
        csv_rows=n,
        files=files,
    )
    need(checked["checked_rows"] + checked["decisions"] == n, "Recheck accounting")
    if freeze:
        need(set(files) == set(metadata["expected"]), "Files")
        changed = [p for p in files if files[p] != metadata["expected"][p]]
        checked.update(different_bytes=changed)
        if changed:
            print("Independent arithmetic passed. Files differing at byte level", changed)
    save(out / "report.json", checked)
    if freeze and strict:
        need(not checked["different_bytes"], "Reference bytes")
    print(
        "Reconstructed",
        n,
        "records with",
        checked["checked_rows"],
        "checked table rows and",
        checked["decisions"],
        "decision rows",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--demo", action="store_true", help="No external packages")
    p.add_argument("--strict", action="store_true", help="Also require exact full result digests")
    args = p.parse_args()
    execute(args.out, args.demo, args.strict)
