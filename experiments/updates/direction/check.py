"""Verify the direction study in a new directory. All inputs are local."""
import argparse
import json
import os
from pathlib import Path
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(HERE))

from issue import digest, need, save, issue, TEST, LEADS
import score
from test_policy import tests


def verify_inputs():
    for path, sig in json.loads((HERE / "manifest.json").read_bytes()).items():
        need(digest(HERE / path) == sig, "Wrong kit member " + path)


def validate_second(root, sealed, out):
    """Check against a separate implementation using date lookups and score vectors."""
    import reference
    keys = ("target", "lead")
    log = {(r["target"], int(r["lead"])): r
           for r in score.read(root / "study/calibration/decisions.csv")}
    proposed = score.index(score.read(sealed / "policy.csv"), keys)
    with ZipFile(root / "joint/inputs.zip") as z:
        reports, curves = reference.documents(z)
    count = 0
    for h in LEADS:
        p = reference.forecast(h, reports, curves, log)
        for ix, t in enumerate(TEST):
            row = proposed[str(t), str(h)]
            for name in ("C", "D", "fixed", "frozen"):
                need(4*p[name][ix] == int(row[name+"_value4"]), f"Reference value {t} {h}")
            for name in ("x", "state", "pair"):
                need(p[name][ix] == int(row[name]), "Reference input " + name)
            need(2*p["half"][ix] == int(row["x"])+int(row["f"]), "Midpoint")
            count += 1
    reference.main(root, out)
    return count


def main(out, root, numerical):
    verify_inputs()
    score.validate_files(root)
    out.mkdir(parents=True, exist_ok=False)
    sealed, graded = out / "issued", out / "scores"
    expected = json.loads((HERE / "expected.json").read_bytes())
    made = issue(root / "joint/inputs.zip", sealed)
    need(made == expected["issued"], "Issue lock")
    checks = tests(root, sealed, out / "negative_tests")
    need(len(checks) == len(set(checks)) == 27, "Test inventory")
    other = None
    if numerical:
        for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            os.environ[var] = "1"
        import numpy as np
        import threadpoolctl
        need(np.__version__ == "2.2.6" and threadpoolctl.__version__ == "3.6.0",
             "Use the supplied requirements")
        with threadpoolctl.threadpool_limits(limits=1):
            scores = score.score(root, sealed, graded, True)
            reference = out / "second"
            count = validate_second(root, sealed, reference)
        need(count == 3012, "Reference calendar")
        other = {f.name: digest(f) for f in sorted(reference.iterdir())}
        need(other == expected["independent"], "Prior independent output")
        need(all(scores[k] == v for k,v in other.items()), "Implementations disagree")
    else:
        scores = score.score(root, sealed, graded)
    required = {k:v for k,v in expected["scores"].items() if numerical or k != "bands.csv"}
    need(scores == required, "Score outputs")
    for name in ("mae.csv", "bands.csv", "decomposition.csv"):
        need(digest(HERE / "results" / name) == expected["independent"][name], name)
    need(digest(HERE / "results/initial.csv") == made["initial.csv"], "Initial map")
    score.validate_seal(sealed)
    score.validate_files(root)
    verify_inputs()
    receipt = dict(mode="replay" if numerical else "audit", decisions=3012, checks=checks,
                   issued=made, seal=score.SEAL, scores=scores, reference=other,
                   band_rows_recomputed=1056 if numerical else 0, inputs=score.FILES)
    save(out / "verified.json", receipt)
    print(f"Verified {receipt['decisions']} decisions, {len(checks)} tests,"
          f" {receipt['band_rows_recomputed']} recomputed band records.")
    print("Receipt SHA-256", digest(out / "verified.json"))


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("output", type=Path, help="New directory")
    args.add_argument("--replay", action="store_true", help="Recompute all bands using both methods")
    args.add_argument("--inputs", type=Path, default=HERE / "data", help="Alternate locked replay root")
    c = args.parse_args()
    main(c.output, c.inputs, c.replay)
