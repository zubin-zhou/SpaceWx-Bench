"""Reproduce the registered halt without choosing among conflicting instrument records."""

from pathlib import Path
from types import SimpleNamespace
import argparse
import hashlib
import json
import cdflib

import audit
from cases import proof, check, data, sha

FILE = "solo_l2_swa-pas-grnd-mom_20251003_v02.cdf"
UTC = "2025-10-03T12:00:00Z"
ORIGINAL = "544de99f3c52ed803f4a79c3c94407e1182b44cede8b1d198ab65d314bdac78b"


def collision(path):
    """Read the failing control only. No software tie-break is permissible."""
    check(
        sha(path) == "b2f5bee534ee719055866cff7f148b06f35822a849f78a76e8f60ed7360e9352",
        "Unexpected control version",
    )
    epochs, _, velocity, n = audit.sample_arrays(path)
    t0 = int(cdflib.cdfepoch.compute_tt2000([2025, 10, 3, 12, 0, 0, 0, 0, 0]))
    within = [i for i, k in enumerate(epochs) if 0 <= int(k) - t0 < 3600 * 10**9]
    slots = {}
    for i in within:
        slots.setdefault(int(epochs[i]), []).append(i)
    repeats = [indices for indices in slots.values() if len(indices) > 1]
    check(
        len(within) == 2766
        and len(slots) == 2737
        and len(repeats) == 29
        and all(len(s) == 2 for s in repeats),
        "Different duplicate structure",
    )
    disagreements = sum(bool(velocity[i, 0] != velocity[j, 0] and n[i] != n[j]) for i, j in repeats)
    check(disagreements == 29, "Different conflicting measurements")
    return dict(
        role="control",
        time=UTC,
        file=FILE,
        file_sha256=sha(path),
        records=len(within),
        epochs=len(slots),
        repeated_epochs=len(repeats),
        different_velocity_and_density=disagreements,
    )


def reproduce(study, cache, workers, offline):
    check(sha(Path(audit.__file__)) == ORIGINAL, "Different audit program")
    attempts = []
    original = audit.inspect

    def inspected(*args):
        attempts.append(args[-1])
        return original(*args)

    audit.inspect = inspected
    try:
        audit.audit(study, cache, workers, offline)
    except ValueError as e:
        if str(e) != "Conflicting epoch" or not attempts or attempts[-1] != UTC:
            raise
    else:
        raise ValueError("The registered stop was not reproduced")
    finally:
        audit.inspect = original
    check(len(attempts) == 46, "Changed inspection order")
    return dict(
        status="stopped_as_specified",
        plan=audit.DESIGN,
        source=ORIGINAL,
        ordered_hour_with_daily_file=len(attempts),
        stop=collision(cache / FILE),
        candidate_or_control_results=None,
        benchmark_labels_changed=0,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--study", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--workers", type=int, choices=range(1, 5), default=3)
    p.add_argument("--offline", action="store_true")
    p.add_argument(
        "--run", type=Path, help="Optional 75-table paper replay to reconstruct all target keys"
    )
    p.add_argument("--inputs", type=Path, help="Override the paper replay input directory")
    a = p.parse_args()
    if a.out.exists():
        p.error("Use a new report filename")
    if a.inputs and not a.run:
        p.error("--inputs requires --run")
    if a.run:
        proof(a.run)
        choices = audit.selection(
            SimpleNamespace(run=a.run, panel=a.run / "transfer", cache=a.inputs or a.run / "inputs")
        )
        check(choices == data(a.study / "sample.json"), "Different feasible targets")
        print("Matched 40 target and 40 control hours.")
    result = reproduce(a.study, a.cache, a.workers, a.offline)
    dst = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("xb") as f:
        f.write(dst)
    print("Reproduced the stop on", UTC, "with 29 conflicting timestamps.")
    print("No support estimate. Report SHA-256", hashlib.sha256(dst).hexdigest())


if __name__ == "__main__":
    main()
