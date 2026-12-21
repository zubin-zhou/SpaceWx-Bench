"""Score a partial point or probability submission on a rolling three-horizon schedule."""

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from fit import archives, digest, grid, label, prior, require, stamp, K, TASKS, OFFSET
from evaluate import read, metrics, policy, uncertainty

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "reproduce"))
from value_rules import decimal_value

HEADER = ["issue_utc", "target_utc", "lead", "prediction"]


def clock(era, task):
    a, b = prior.BENCH[era]
    for year in range(a, b + 1):
        for k in K:
            for t in grid(era, year, task, k):
                yield stamp(t), stamp(t + k - OFFSET[task]), str(k)


def template(path, era, task):
    with path.open("x", encoding="utf8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(HEADER)
        for row in clock(era, task):
            w.writerow([*row, ""])


def load(path, era, task):
    lookup = {k: i for i, k in enumerate(clock(era, task))}
    values = np.full(len(lookup), np.nan)
    with path.open(encoding="utf-8-sig", newline="") as f:
        r = csv.reader(f, strict=True)
        require(next(r, None) == HEADER, "Submission schema")
        for i, row in enumerate(r, 2):
            require(len(row) == 4 and tuple(row[:3]) in lookup, f"Key at line {i}")
            j = lookup[tuple(row[:3])]
            v = decimal_value(row[3], {"entry": 1, "Kp": 9}.get(task), f"Value at {i}")
            require(
                not np.isfinite(values[j]),
                f"Duplicate or invalid value at line {i}",
            )
            values[j] = v
    return values


def contrast(y, time, pred, event):
    values = uncertainty(y, pred, time, event)
    base = {key: metrics(y, m, event) for key, m in pred.items()}
    result = []
    for a, b in [
        ("candidate", "reference"),
        ("reuse", "candidate"),
        ("reuse", "reference"),
        ("reference_reuse", "reference"),
        ("reuse", "reference_reuse"),
    ]:
        gap = values["block"][a] - values["block"][b]
        change = pred[a] != pred[b]
        count = len(set((time.year * 100 + (time.dayofyear - 1) // 28)[change]))
        obj = dict(
            a=a,
            b=b,
            delta=values["est"][a] - values["est"][b],
            changed=int(change.sum()),
            active_blocks=count,
        )
        if count >= 2:
            obj["interval"] = np.quantile(gap, [0.025, 0.975]).tolist()
        result.append(obj)
    return dict(scores=base, comparisons=result)


def score(args):
    v = load(args.submission, args.era, args.task)
    root = args.forecasts
    src = root / (args.era + ".csv")
    seal = json.loads((root / "forecast.json").read_bytes())
    require(digest(src) == seal["files"][args.era], "Reference file identity")
    g = read(src)
    f = g.loc[g.task == args.task].reset_index(drop=True)
    require(
        list(zip(f.issue_utc, f.target_utc, f.lead.astype(str)))
        == list(clock(args.era, args.task)),
        "Registration",
    )
    location = argparse.Namespace(cache=args.source, history=args.source, recent=args.source)
    if args.fallback == "persistence":
        require(args.task == "Dst", "The persistence option requires Dst")
    first, x, kp = archives(location, args.era)
    if args.fallback == "persistence":
        a, b = prior.BENCH[args.era]
        issue = np.concatenate(
            [grid(args.era, y, args.task, k) for y in range(a, b + 1) for k in K]
        )
        f["persistence"] = x[issue - first - 2, 0]
    ref = f[args.reference].to_numpy(copy=True)
    f["reference"] = ref
    rival = policy(f.assign(strict=ref))
    f["strict"] = v
    # Align before attaching labels. For an unfilled row both services use the same fallback.
    updated = policy(f)
    require(updated.target_utc.equals(rival.target_utc), "Reference alignment")
    event = args.task == "entry"
    info = dict(
        era=args.era,
        task=args.task,
        metric="Brier" if event else "RMSE",
        fallback=args.fallback,
        reference=args.reference,
        submission_sha256=digest(args.submission),
        leads={},
    )
    start, end = prior.BENCH[args.era]
    for k, row in f.groupby("lead"):
        t = np.concatenate([grid(args.era, year, args.task, k) for year in range(start, end + 1)])
        y = label(args.task, t - first, k, x[:, 0], kp)
        if k == 24:
            truth = dict(zip(row.target_utc, y))
        u, w = row.strict.to_numpy(), row.reference.to_numpy()
        both = np.isfinite(u) & np.isfinite(w)
        base = row[args.fallback].to_numpy()
        fill = lambda p: np.where(np.isfinite(p), p, base)
        info["leads"][str(k)] = dict(
            scheduled=len(row),
            candidate=metrics(y, u, event),
            reference=metrics(y, w, event),
            common=int(both.sum()),
            candidate_common=metrics(y[both], u[both], event),
            reference_common=metrics(y[both], w[both], event),
            candidate_complete=metrics(y, fill(u), event),
            reference_complete=metrics(y, fill(w), event),
        )
    y = updated.target_utc.map(truth).to_numpy()
    t = pd.DatetimeIndex(pd.to_datetime(updated.issue_utc, utc=True))
    methods = {
        name: updated[key].fillna(updated[args.fallback]).to_numpy()
        for name, key in [("candidate", "strict"), ("reuse", "stale"), ("reference", "reference")]
    }
    methods["reference_reuse"] = rival.stale.fillna(rival[args.fallback]).to_numpy()
    info["aligned"] = dict(
        reference_source_counts={str(i): int((rival.used == i).sum()) for i in (24, 48, 72, 0)},
        n=len(y),
        source_counts={str(i): int((updated.used == i).sum()) for i in (24, 48, 72, 0)},
        **contrast(y, t, methods, event),
    )
    with args.out.open("x", encoding="utf8", newline="") as f:
        json.dump(info, f, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--task", choices=TASKS, required=True)
    p.add_argument("--era", choices=tuple(prior.BENCH), required=True)
    p.add_argument("--out", type=Path, required=True)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--template", action="store_true")
    mode.add_argument("--submission", type=Path)
    p.add_argument(
        "--source", type=Path, help="Directory of locked OMNI2 annual files for the selected era"
    )
    p.add_argument(
        "--forecasts", type=Path, help="Directory with forecast.json and the selected era CSV"
    )
    p.add_argument(
        "--reference",
        choices=["strict", "native", "inclusive", "linear", "climate"],
        default="native",
    )
    p.add_argument(
        "--fallback",
        choices=["native", "inclusive", "linear", "climate", "persistence"],
        default="climate",
    )
    args = p.parse_args()
    if args.template:
        template(args.out, args.era, args.task)
    else:
        require(args.source and args.forecasts, "Supply --source and --forecasts")
        with threadpool_limits(limits=1):
            score(args)
