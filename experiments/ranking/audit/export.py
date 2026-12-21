"""Derive block summaries, with the frozen sensitivity calculation still executed.

Only needed by custodians who have the original registered four-task analysis.
Use a new I/O folder outside any release tree. No per-time forecast or reading
is exported. Replaying the public statistics does not import this module.
"""

from argparse import ArgumentParser
import csv
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from threadpoolctl import threadpool_limits

HERE = Path(__file__).resolve().parent


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def summarize(cases, out):
    """Accumulate in time order, keeping zero-count scheduled blocks for Wind."""
    fields = (
        "task",
        "period",
        "comparison",
        "part",
        "family",
        "metric",
        "width",
        "stratum",
        "unit",
        "n",
        "sum",
        "scheduled",
    )
    tallies = Counter()
    count = Counter()
    with out.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        for meta, days, groups, good, losses, names in cases:
            check(
                len(days) == len(groups) == len(good)
                and losses.shape == (int(good.sum()), len(names)),
                "Misaligned case",
            )
            orb = meta["task"] in {"solo", "psp"}
            check(np.isfinite(losses).all(), "Loss is not finite")
            for width in [0] if orb else [28, 56]:
                if orb:
                    labels = [("orbit", str(g)) for g in groups]
                    indices = sorted(set(x for x, ok in zip(labels, good) if ok))
                else:
                    labels = [(str(d.year), (d.timetuple().tm_yday - 1) // width) for d in days]
                    indices = sorted(set(labels))
                schedule = Counter(labels)
                check(set(schedule) == set(indices), "Missing a complete orbit")
                by = {key: [] for key in indices}
                stream = iter(losses)
                for tag, ok in zip(labels, good, strict=True):
                    if ok:
                        by[tag].append(next(stream))
                check(next(stream, None) is None, "Unused loss rows")
                for c, name in enumerate(names):
                    for (stratum, unit), values in by.items():
                        # Python scalar additions deliberately avoid pairwise vector summation.
                        tot = 0.0
                        for row in values:
                            tot += float(row[c])
                        writer.writerow(
                            dict(
                                meta,
                                metric=name,
                                width=width,
                                stratum=stratum,
                                unit=unit,
                                n=len(values),
                                sum=repr(tot),
                                scheduled=schedule[stratum, unit],
                            )
                        )
                        tallies[meta["task"]] += 1
                        count[meta["task"], len(values)] += 1
    print(dict(tallies))
    print(
        "Smallest nonempty counts",
        {task: min(n for t, n in count if t == task and n > 0) for task in tallies},
    )


def run(main, materials, registered, previous, output, fractions=None):
    spec = json.loads((HERE / "lock.json").read_bytes())
    check(
        digest(HERE / "lock.json")
        == "a57ff295c476ec6e6c4ef7f3c518a375da18386372fb39fd71b32695f1d01c7c",
        "Study identity",
    )
    src = fractions or main / "experiments/fractions"
    check(digest(src / "inputs.json") == spec["fractions"], "Manifest")
    inputs = json.loads((src / "inputs.json").read_bytes())
    for folder, records in [
        (main, inputs["main"]),
        (materials, inputs["full"]),
        (registered, inputs["private"]),
        (previous, spec["intermediates"]),
    ]:
        for key, expected in records.items():
            check(digest(folder / key) == expected, key)
    check(digest(previous / "receipt.json") == spec["replay"], "Reference replay")
    sys.path.insert(0, str(src))
    import sensitivity

    original = sensitivity.process
    output.mkdir(parents=True)

    def consume(cases, *args):
        original(cases, *args)
        summarize(cases, output / "blocks.csv")

    sensitivity.process = consume
    with threadpool_limits(limits=1):
        sensitivity.run(
            main,
            previous / "issued",
            previous / "midnight",
            previous / "initial",
            previous / "second",
            previous / "amp",
            output / "recheck",
            registered,
            materials,
            previous / "wind",
        )
    for f in (output / "recheck").iterdir():
        check(digest(f) == digest(previous / "final" / f.name), "Different result " + f.name)
    print("Exported", digest(output / "blocks.csv"))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for k in ("main", "materials", "registered", "previous", "output"):
        p.add_argument(k, type=Path)
    p.add_argument("--fractions", type=Path, help="Optional separate frozen script directory")
    run(**vars(p.parse_args()))
