"""Reproduce the paired-feed tables, then independently verify the input and predictions.

Use --download only for acquiring the three provider caches. With no --download
this command is entirely offline. Private intermediates contain provider data.
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic
from threadpoolctl import threadpool_limits
import hours
import forecast
import routes
import score
import gaps
import kyoto
import verify_data
import verify_forecasts
import verify_scores
import check_submit


def run(a):
    t = monotonic()
    ref = a.reference.resolve()
    dest = a.out.resolve()
    hours.need(not dest.is_relative_to(ref), "Keep output separate from reference")
    dest.mkdir(exist_ok=False, parents=True)
    folder = dest / "inputs"
    if a.download:
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(hours.HERE.parent / "magnet/retrieve.py"),
                "--cache",
                str(a.magnet),
            ],
            check=True,
        )
    hours.build(a.magnet, a.omni, folder, a.download)
    frozen = ref / "forecasts/streams"
    use = frozen
    if a.refit:
        use = dest / "frozen"
        forecast.run(folder, use)
    model = json.loads((use / "seal.json").read_bytes())
    baseline = json.loads((frozen / "seal.json").read_bytes())
    hours.need(
        baseline["inputs"] == model["inputs"] and model["rows"] == baseline["rows"],
        "Reference scope",
    )
    frames, _ = routes.panels(folder, use)
    seal = dest / "routes.json"
    hours.write(seal, routes.freeze(frames, use))
    print("Fixed choices", hours.digest(seal), flush=True)
    tables = dest / "outputs/streams"
    score.run(folder, use, seal, a.magnet, a.omni, tables)
    gaps.run(folder, tables)
    labels = kyoto.acquire(a.kyoto, a.download)
    kyoto.validate(labels, score.observations(a.magnet, a.omni)["test_c"], tables / "final.csv")
    proof = dest / "private"
    verify_data.run(a.magnet, a.omni, a.kyoto, folder, proof)
    f = verify_forecasts.run(proof, use, seal, dest / "trees.json")
    scores = verify_scores.run(proof, use, tables, dest / "check-tables.json")
    # Always test the accessible public forecast against its frozen result set.
    cli = check_submit.run(
        ref, folder, a.magnet, a.omni, ref / "outputs/streams", dest / "participant"
    )
    sys.path.insert(0, str(hours.HERE.parents[1] / "reproduce"))
    from updates import compare

    diffs = {
        k: compare(tables / (k + ".csv"), ref / "outputs/streams" / (k + ".csv"))
        for k in scores["tables"]
    }
    hours.need(
        len(diffs) == 11 and sum(x["rows"] for x in diffs.values()) == 6758, "Table record count"
    )
    if not a.refit:
        hours.need(all(k["byte_identical"] for k in diffs.values()), "Replay differs")
        hours.need(
            hours.digest(seal) == hours.digest(ref / "checks/streams-routes.json"),
            "Routing differs",
        )
    report = dict(
        status="passed",
        refit=bool(a.refit),
        prediction_match=model["forecasts"] == baseline["forecasts"],
        model_match=model["models"] == baseline["models"],
        eligibility=model["ineligible"],
        verifications=f,
        scores=scores,
        participant=cli,
        files=diffs,
        seconds=round(monotonic() - t, 2),
    )
    hours.write(dest / "report.json", report)
    print("Verified 11 tables with 6,758 rows in", report["seconds"], "s", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "out", "magnet", "kyoto"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--omni", type=Path, action="append", required=True)
    p.add_argument("--download", action="store_true")
    p.add_argument("--refit", action="store_true")
    with threadpool_limits(limits=1):
        run(p.parse_args())
