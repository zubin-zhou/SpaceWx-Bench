"""Stand-alone submission example. Copy just this script and one exported view."""

import argparse
from hashlib import sha256
import json
from pathlib import Path


def order(view):
    # Replace this function to submit another priority rule. The view
    # contains no realized answers. Only positive total width matters.
    pairs = [(k, c - a, d - b) for k, a, b, c, d in view["records"] if c > a or d > b]
    w = sum(x for _, x, _ in pairs) or 1
    v = sum(y for _, _, y in pairs) or 1
    return [k for cost, k in sorted((-(x * v + y * w), k) for k, x, y in pairs)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--view", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    raw = args.view.read_bytes()
    data = json.loads(raw)
    serialized = json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    answer = {"view": sha256(serialized.encode("ascii")).hexdigest(), "order": order(data)}
    with args.out.open("x", encoding="utf8", newline="\n") as f:
        json.dump(answer, f, sort_keys=True, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main()
