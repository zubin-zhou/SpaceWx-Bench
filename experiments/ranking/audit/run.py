"""Small public replay of the matched audits, participant and block statistics."""

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def save(path, data):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(data, f, sort_keys=True, indent=2)
        f.write("\n")


def run(name, *args, numeric=False):
    env = dict(os.environ)
    for k in (
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "OMP_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "BLIS_NUM_THREADS",
    ):
        env[k] = "1"
    subprocess.run(
        [sys.executable, "-IB" if numeric else "-IBS", HERE / name, *args], env=env, check=True
    )


def integrity(inputs):
    locks = load(HERE / "assets.json")
    for name, check in locks.items():
        path = inputs / name
        require(path.is_file() and sha(path) == check, "Input mismatch " + name)
    return sha(HERE / "assets.json")


def replay(inputs, out, mode):
    require(sys.version_info[:2] == (3, 11), "Use CPython 3.11")
    manifest = integrity(inputs)
    out.mkdir(parents=True)
    sys.path.insert(0, str(HERE))
    from why import why

    archive = inputs / "inputs.zip"
    proofs = inputs / "proofs.json"
    costs = out / "matched"
    limits = out / "size"
    save(out / "why.json", why(archive))
    run("matched.py", archive, proofs, costs)
    run("size.py", archive, inputs / "sizeproofs.json", limits)
    run("exercise.py", archive, proofs, inputs / "coarse.json", out / "participant")
    files = [
        "why.json",
        "matched/counts.json",
        "matched/comparison.csv",
        "matched/columns.csv",
        "matched/uniform.csv",
        "size/limits.csv",
        "size/weights.csv",
        "participant/exercise.json",
    ]
    if mode == "replay":
        import numpy as np
        import threadpoolctl

        require(
            (np.__version__, threadpoolctl.__version__) == ("2.2.6", "3.6.0"),
            "Use the locked wheels",
        )
        run("replica.py", archive, costs, proofs, out / "independent.json", numeric=True)
        run(
            "check_size.py",
            archive,
            inputs / "sizeproofs.json",
            limits,
            out / "check_size.json",
            numeric=True,
        )
        run("stability.py", archive, out / "stability", numeric=True)
        run(
            "check_stability.py",
            archive,
            out / "stability",
            inputs / "omissions.json",
            out / "sensitivity",
            numeric=True,
        )
        run("intervals.py", inputs / "blocks.csv", out / "intervals", numeric=True)
        run(
            "check_intervals.py",
            out / "intervals",
            out / "independent_stats.json",
            "--blocks",
            inputs / "blocks.csv",
            "--reference",
            inputs / "reference.json",
            numeric=True,
        )
        files += ["independent.json", "check_size.json", "independent_stats.json"]
        for folder in ("stability", "sensitivity", "intervals"):
            files += [p.relative_to(out).as_posix() for p in sorted((out / folder).iterdir())]
    observed = {name: sha(out / name) for name in sorted(files)}
    expected = load(HERE / "expected.json")[mode]
    require(
        observed == expected,
        "Unexpected outputs "
        + str(
            sorted(
                k for k in observed.keys() | expected.keys() if observed.get(k) != expected.get(k)
            )
        ),
    )
    require(manifest == integrity(inputs), "Inputs changed")
    save(
        out / "environment.json",
        dict(
            python=platform.python_version(),
            system=platform.system(),
            architecture=platform.machine(),
            mode=mode,
        ),
    )
    save(
        out / "receipt.json",
        dict(mode=mode, files=observed, manifest=manifest, version="comparison-1"),
    )
    print("Verified", len(observed), "outputs. Receipt SHA-256", sha(out / "receipt.json"))


if __name__ == "__main__":
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("inputs", type=Path, help="Directory of numerical assets")
    ap.add_argument("output", type=Path, help="New directory to create")
    ap.add_argument("--mode", choices=("audit", "replay"), default="audit")
    args = ap.parse_args()
    replay(args.inputs, args.output, args.mode)
