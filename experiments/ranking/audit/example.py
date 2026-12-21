"""Participant side. Receives nine forecast fields and keys, no verification data.

Use one version at a time. Edit predict to supply a different transformation.
Kp units are thirds, probability units are percentage points.
"""

import argparse
import csv
from pathlib import Path


def predict(kp, chance, mode):
    if mode == "copy":
        return kp, chance
    if mode == "constant":
        return [6] * 8, 5
    # Round Kp to whole units and probability to ten percentage points.
    return [3 * ((x + 1) // 3) for x in kp], 10 * ((chance + 5) // 10)


def transform(path, out, mode):
    with (
        path.open(encoding="utf8", newline="") as f,
        out.open("x", encoding="utf8", newline="") as g,
    ):
        src = csv.reader(f)
        dest = csv.writer(g, lineterminator="\n")
        dest.writerow(next(src))
        for row in src:
            a, b = predict(list(map(int, row[6:14])), int(row[14]), mode)
            dest.writerow([*row[:6], *a, b])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("features", type=Path)
    p.add_argument("submission", type=Path)
    p.add_argument("--mode", choices=("copy", "constant", "coarse"), default="coarse")
    args = p.parse_args()
    transform(args.features, args.submission, args.mode)
