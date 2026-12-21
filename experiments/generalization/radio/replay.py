"""Reproduce the complete D6 extension from fixed numerical inputs, offline.

Optional --cache and --history read specified original files. Optional --refit
fits every model again and checks exact identity in the reference environment.
"""

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PEAKS = HERE.parent / "flare/data/peaks.csv"
LOCK = "515292f13f9217ca9ccf64dbfe75241f2eac53c5395fac00e0961cc7ec4a8768"


def digest(f):
    return sha256(f.read_bytes()).hexdigest()


def check(p, identity):
    if not p.is_file() or p.is_symlink() or digest(p) != identity:
        raise ValueError("Unexpected contents of " + str(p))


def main(a):
    lock = HERE / "freeze.json"
    check(lock, LOCK)
    files = json.loads(lock.read_bytes())
    root = a.out.resolve()
    root.mkdir(exist_ok=False, parents=True)
    called = []
    env = dict(os.environ)
    for key in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        env[key] = "1"

    def call(script, *args, **options):
        opts = [value for k, q in options.items() for value in ("--" + k, str(q))]
        index = len(called) + 1
        called.append(script)
        print(f"{index:02d} {script}", flush=True)
        subprocess.run(
            [sys.executable, "-B", str(HERE / (script + ".py")), *args, *opts],
            cwd=root,
            env=env,
            check=True,
        )

    if a.cache:
        paths = dict(cache=a.cache.resolve())
        call("curate", "--verify", **paths, out="sources")
        call("curate", "--labels", "--verify", **paths, out="observations")
        call("read_report", "--verify", **paths, out="observed")
        call("raw_review", **paths, history=a.history.resolve(), out="raw")
        check(root / "raw/context.csv", digest(HERE / "data/context.csv"))
    call("grid", out="grid")
    call("views", grid="grid", out="views")
    call("opening", grid="grid", out="opening")
    call("decisions", out="decisions")
    for k in (
        "grid/grid.json",
        "views/views.json",
        "opening/opening.json",
        "opening/views/views.json",
        "decisions/segments.csv",
    ):
        check(root / k, files[k])
    fit = HERE / "sealed"
    shift = HERE / "shifted"
    if a.refit:
        call("fit_models", views="views", jobs=a.jobs, out="refit")
        call("fit_opening", views="opening/views", jobs=a.jobs, out="refit-opening")
        for label, path in (("refit", fit), ("refit-opening", shift)):
            for name in ("predictions.csv", "models.json.gz", "seal.json"):
                check(root / label / name, digest(path / name))
        fit = root / "refit"
        shift = root / "refit-opening"
    run = dict(grid="grid", fit=fit)
    more = dict(opening="opening", shift=shift)
    call("audit_inputs", **run, views="views", out="input-check.json")
    call("timing", grid="grid", out="timing")
    call("score", **run, out="scores")
    call("information", grid="grid", out="info")
    call("profiles", decisions="decisions", peaks=PEAKS, out="profile")
    call("before", **run, **more, out="before")
    call("audit_scores", **run, scores="scores", info="info", out="score-check.json")
    call(
        "audit_window",
        **run,
        **more,
        before="before",
        info="info",
        decisions="decisions",
        profile="profile",
        peaks=PEAKS,
        out="crosscheck",
    )
    call("submit", views="views", template="blank.csv")
    call("starter", views="views", template="blank.csv", out="starter.csv")
    call("submit", **run, views="views", score="starter.csv", out="example")
    call(
        "test_submit",
        **run,
        views="views",
        scores="scores",
        blank="blank.csv",
        out="submission-check.json",
    )
    for k, value in files.items():
        check(root / k, value)
    report = dict(
        identities=LOCK,
        peaks=digest(PEAKS),
        main=digest(fit / "seal.json"),
        shift=digest(shift / "seal.json"),
        files=len(files),
        refit=a.refit,
        source_check=bool(a.cache),
        steps=called,
    )
    with (root / "replay.json").open("x", newline="\n", encoding="ascii") as f:
        json.dump(report, f, indent=2, sort_keys=True)
        f.write("\n")
    print(
        "Verified", len(files), "files and", len(called), "commands", digest(root / "replay.json")
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True, help="New directory")
    p.add_argument("--cache", type=Path, help="Read the complete original-file cache")
    p.add_argument("--history", type=Path, help="Earlier RSGA ZIP")
    p.add_argument(
        "--refit",
        action="store_true",
        help="Repeat the reference fits (requires exact training environment)",
    )
    p.add_argument("--jobs", choices=(1, 2), type=int, default=1)
    a = p.parse_args()
    if bool(a.cache) != bool(a.history):
        p.error("Provide both --cache and --history, or omit both")
    main(a)
