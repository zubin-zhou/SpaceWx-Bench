"""Verify the R1 false-alarm endpoints using the Frozen kit (Python 3.11)."""
import subprocess
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import zipfile

import numpy as np

HERE = Path(__file__).resolve().parent
DIGEST = "9cdbc89004e9c0cd592c721a4f6ac1316fea9c461babdaadcd60716981a609c9"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def replay(root):
    runtime = root / "runtime"
    sys.path[:0] = [str(runtime / "analysis/warnings"), str(runtime)]
    os.environ["REP"] = str(runtime)
    import matched as m
    import paired as dp

    panels = m.load(omni=True)[4]  # Shared calendars only. Scores below use Proxy.
    with np.load(root / "proxy.npz") as inputs:
        data = dict(inputs)
    validation = panels[0]
    quiet = np.flatnonzero(validation.y == 0)
    cuts = {}
    for name in ("Bulletin", "History"):
        scores = m.score_options(validation, data[name], data["fallback"])[:, 0].reshape(2, -1)
        cuts[name] = m.recount.calibrate(scores, validation.ties, quiet)
        flags = m.recount.alert(scores, validation.ties, cuts[name])
        check(flags[:, quiet].any(0).sum() == 127, "Validation budget changed")

    truth = {r["target_utc"]: int(r["gfz"]) for r in m.read("KP", "verify")}
    rows = []
    for panel in panels[1:]:
        panel.y = np.array([truth[t] for t in panel.t])
        left, right = [m.decisions(panel, m.score_options(panel, data[n], data["fallback"]), cuts[n])
                       for n in ("Bulletin", "History")]
        def hours(missing):
            return [int(dp.outcome(panel, flags, missing).false.sum()) for flags in (left, right)]

        b0, h0 = hours([])
        # U48 = 48 * change in hits - change in false hours.
        # Drop all storm terms BEFORE optimization to isolate saved hours.
        terms = [term for term in dp.compile_changes(panel, left, right) if not term[0]]
        for side, delta, missing in dp.extrema(panel, terms, 2, "U48"):
            ids = set(missing)
            runs = sum(i in panel.gaps or i - 1 not in ids for i in ids)
            check(len(ids) <= len(panel.files) // 20 and runs <= 2, "Invalid loss pattern")
            b, h = hours(missing)
            check(b - h == b0 - h0 + delta, "Replay disagrees with optimum")
            rows.append(dict(year=str(panel.year), endpoint=side, saved_hours=b-h,
                             bulletin_hours=b, history_hours=h, runs=int(runs),
                             missing=[str(panel.files[i]) for i in sorted(ids)]))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path, nargs="?", default=HERE.parents[1]/"kits/SpaceWx-Bench-Frozen.zip")
    args = parser.parse_args()
    check(hashlib.sha256(args.kit.read_bytes()).hexdigest() == DIGEST, "Expected the pinned Frozen ZIP")
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(args.kit) as archive:
            archive.extractall(tmp)
        # Exit the worker before cleanup so Windows releases the input ZIP handles.
        result = subprocess.check_output([sys.executable, __file__, "--worker", tmp])
        rows = json.loads(result)
    for row in rows:
        print(row["year"], row["endpoint"], row["saved_hours"], "hours,", len(row["missing"]), "files")
    totals = [sum(r["saved_hours"] for r in rows if r["endpoint"] == side) for side in ("min", "max")]
    check(totals == [63, 264], "Combined bounds changed")
    check(rows == json.loads((HERE/"endpoints.json").read_text(encoding="utf-8")), "Witnesses differ")
    print("Verified 63 to 264 false-alarm hours saved.")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        print(json.dumps(replay(Path(sys.argv[2])/"SpaceWx-Bench-Frozen")))
    else:
        main()
