"""One example online forecaster. No benchmark imports, repository or test file needed.

Read the earlier labeled examples from train.csv if fitting a model. The
example itself takes the median of three complete daily observation slots.
Only one test row arrives before an answer must be posted.
"""

import json
from statistics import median
import sys


def predict(row):
    if any(row[f"missing{j}"] == "1" for j in (1, 2, 3)):
        return None
    return median(int(row[f"lag{j}"]) for j in (1, 2, 3))


if __name__ == "__main__":
    last = ""
    for line in sys.stdin:
        request = json.loads(line)
        inputs = request["inputs"]
        if "observed" in inputs or "label_release" in inputs or inputs["decision_utc"] <= last:
            raise ValueError("Unexpected stream")
        last = inputs["decision_utc"]
        value = predict(inputs)
        print(json.dumps({"key": request["key"], "sfu": value}, allow_nan=False), flush=True)
