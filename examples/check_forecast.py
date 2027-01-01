"""Run from the checkout root with python examples/check_forecast.py."""
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def run(*args):
    subprocess.run([sys.executable, "-B", "-m", "spacewx", *args], check=True)


def check(task, directory):
    old, new, csv = [directory / (task + suffix) for suffix in ("old", "new", "csv")]
    run("develop", "KP" if task == "D7" else task, "--out", old)
    run("evaluate", task, "--model", "examples/example.py", "--out", new)
    run("evaluate", task, "--submission", new / "predictions", "--out", csv)
    for source in (old / "scores", old / "predictions"):
        for file in source.glob("*.csv"):
            rel = file.relative_to(old)
            assert file.read_bytes() == (new / rel).read_bytes(), rel
            if source.name == "scores":
                assert file.read_bytes() == (csv / rel).read_bytes(), rel
    assert (new / "scores/scores.csv").stat().st_size
    print(task, "passed")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        for task in ("D7", "D4", "D5", "D6"):
            check(task, Path(temp))
