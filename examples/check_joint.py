"""Run from the checkout root after warning both with examples/example.py."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def read(path):
    with path.open(newline="", encoding="utf8") as stream:
        return list(csv.DictReader(stream))


def check(base, out):
    for task, prefix, cost in [("R1", "storm", "false_hours"), ("R3", "flare", "false_days")]:
        report = base / task / "report"
        witness = json.loads((report / "witnesses.json").read_bytes())["periods"]["2025"]["low"]
        dest = out / task
        subprocess.run([sys.executable, "-B", "-m", "spacewx", "joint", "--storm", base,
                        "--flare", base, "--missing", *[f[:12] for f in witness["missing"]],
                        "--out", dest], check=True)
        rows = read(dest / "joint.csv")
        intact, loss = rows[:2]
        expected = witness["models"]["entry"]
        for row, key, false in [(intact, "full", "full_false"), (loss, "score", "false")]:
            assert int(row[prefix + "_hits"]) == expected[key]
            assert int(row[cost]) == expected[false]
        events = [r for r in read(dest / "events.csv")
                  if r["scenario"] == "outage" and r["service"] == prefix]
        assert sorted(r["event"] for r in events if r["intact_h"] and not r["notice_h"]) == expected["lost"]
        assert sorted(r["event"] for r in events if not r["intact_h"] and r["notice_h"]) == expected["gained"]
        assert len(rows) == 2 + len(witness["missing"])
        print(task, "passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        check(Path(sys.argv[1]), Path(temp))
