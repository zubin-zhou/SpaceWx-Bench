"""Example external method: mean of the six latest replay-ready scalar hours."""

from argparse import ArgumentParser
import csv
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manifest_gate import verify_manifest
from public_roster import HOUR, TASKS, public_rows
from rebuild_public_subset import select


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--task", choices=TASKS, required=True)
    for key in ("manifest", "source", "candidate", "out"):
        cli.add_argument("--" + key, required=True, type=Path)
    args = cli.parse_args()
    sys.path.insert(0, str(args.candidate.resolve()))
    import replay

    verify_manifest(args.manifest)
    with ZipFile(args.manifest) as raw:
        rows, origins = public_rows(raw, args.task)
        names = replay.inventory(raw, TASKS[args.task][0], np.array([], dtype="<i8"), "refit")
        if args.task == "c1":
            names = {key: value for key, value in names.items() if key.endswith(".asc")}
            series = replay.combine(select(args.source, names, replay, require_all=True), replay.load_mfi)["field"]
        else:
            names = {key: value for key, value in names.items() if key.startswith("omni/") and "2026" not in key}
            series = replay.combine(select(args.source, names, replay, require_all=True), replay.load_dst)
    history = origins[:, None] - np.arange(2, 8) * HOUR
    forecasts = replay.values(series, history.ravel()).reshape(history.shape).mean(axis=1)
    with args.out.open("x", newline="", encoding="utf-8") as output:
        writer = csv.writer(output)
        writer.writerow(("issue_utc", "target_utc", "prediction_nt"))
        for row, prediction in zip(rows, forecasts):
            writer.writerow((row["issue_utc"], row["target_hour_start_utc"], repr(float(prediction))))


if __name__ == "__main__":
    main()
