"""Sequential D6 interface for a trusted, user-supplied Python forecaster.

One fresh working directory and process per year and lead. Writes a training
CSV with eligible labels, then sends one feature row through stdin, waiting for
its keyed answer before sending another. Never execute untrusted code. A new
process and a narrow input channel do not constitute a system sandbox.
"""

from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys
from contextlib import contextmanager
from uuid import uuid4

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fit_models import prepared
from source import require
from grid import export
from submit import KEY, SCHEMA, YEARS, HORIZONS, calendar, read_submission, number


def reply(line, key):
    def strict(pairs):
        out = dict(pairs)
        require(len(out) == len(pairs), "Duplicate response field")
        return out

    require(line.endswith("\n") and len(line) < 2048, "Expected a short JSON line")
    record = json.loads(line, object_pairs_hook=strict)
    require(
        type(record) is dict and set(record) == {"key", "sfu"} and record["key"] == list(key),
        "Unexpected answer",
    )
    y = record["sfu"]
    if y is None:
        return "withheld", "", ""
    require(type(y) in (float, int), "Expected number or null")
    number(str(y))
    return "issued", key[-1], str(y)


@contextmanager
def scratch(parent):
    # On Windows, inherit the output directory ACL. CPython's private
    # temporary directory can exclude a restricted worker token.
    path = parent.resolve() / ("radio-fold-" + uuid4().hex)
    path.mkdir(mode=0o755 if sys.platform == "win32" else 0o700)
    try:
        yield path
    finally:
        require(path.resolve() == path and not path.is_symlink(), "Changed scratch path")
        (path / "train.csv").unlink(missing_ok=True)
        if not any(path.iterdir()):
            path.rmdir()


def run_fold(program, folder, schedule, parent):
    config, train, test = prepared(folder)
    with scratch(parent) as base:
        (base / "train.csv").write_bytes((folder / "train.csv").read_bytes())
        require(len(train) == config["train_count"], "Training data")
        # The script path is absolute, the per-fold working directory contains
        # only train.csv. No --views, future rows, repository or label path is sent.
        with subprocess.Popen(
            [sys.executable, "-u", "-B", str(program)],
            cwd=base,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            encoding="ascii",
            text=True,
            bufsize=1,
        ) as worker:
            try:
                for row in test:
                    which = tuple(row[k] for k in KEY)
                    cutoff, ready = schedule[which]
                    request = dict(key=which, inputs=row, train_before_utc=cutoff)
                    worker.stdin.write(json.dumps(request, allow_nan=False) + "\n")
                    worker.stdin.flush()
                    result = reply(worker.stdout.readline(2048), which)
                    yield which, dict(zip(SCHEMA, (*which, cutoff, ready, *result), strict=True))
                worker.stdin.close()
                require(
                    not worker.stdout.read(1) and worker.wait() == 0,
                    "Extra response or unsuccessful exit",
                )
            finally:
                if worker.poll() is None:
                    worker.kill()
                    worker.wait()


def issue(views, program, out):
    schedule = calendar(views)
    answers = {}
    for year in YEARS:
        for horizon in HORIZONS:
            directory = views / f"{year}-{horizon}"
            for key, row in run_fold(program, directory, schedule, out.parent):
                require(key not in answers, "Repeated forecast")
                answers[key] = row
    require(answers.keys() == schedule.keys(), "Missing answer")
    export(out, [answers[q] for q in schedule])
    estimates, h = read_submission(out, schedule)
    print(
        "One-at-a-time forecasts",
        sum(v is not None for v in estimates.values()),
        "of",
        len(answers),
        h,
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--views", type=Path, required=True)
    p.add_argument(
        "--program", type=Path, default=HERE / "online.py", help="Run only code that you trust"
    )
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    issue(a.views, a.program.resolve(strict=True), a.out)
