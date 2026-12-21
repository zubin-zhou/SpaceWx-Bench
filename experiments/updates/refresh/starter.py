"""An entrant sees one year of decision keys and a strictly earlier loss history.

This program reads one JSON object on stdin and writes one JSON object on stdout.
Replace choose() to submit a different rule. The example reproduces the shared
minimax probability in choice.md. It uses only the standard library.
"""

import json
import math
import sys


def choose(valid, key):
    old, new, learner, status = key
    # Pool over previously known statuses only if the matched one lacks support.
    for pool in (False, True):
        costs = {j: [] for j in ("Dst", "Kp", "entry", "occupancy")}
        for y, o, h, m, c, b, early, j, n, base, d, w in valid["rows"]:
            if (o, h, m) == (old, new, learner) and (pool or status == c):
                costs[j].append((base, d, w))
        if not all(costs.values()):
            continue
        sums = [tuple(map(math.fsum, zip(*z))) for z in costs.values()]
        if min(v[0] for v in sums) <= 0:
            continue
        ratios = [(d - w) / base for base, d, w in sums]
        a = max(0, *ratios)
        b = max(0, *[-x for x in ratios])
        return b / (a + b) if a + b else 0.5
    return 0.5


def main():
    panel = json.load(sys.stdin)
    valid = panel["history"]
    print(
        json.dumps(
            dict(year=valid["year"], p_D=[format(choose(valid, k), ".20f") for k in panel["keys"]]),
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
