"""Retrospective comparison to pre-inspection bounds and an adaptive policy."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from budget import characterize
from cases import answers, digest, names, view
from proof import first_proof, need, priority, signs
from study import csv_out, save, box_fields, filehash

EXTRA = "a7d79f0641dfbe75090c0e1ce47dada4aa8306c2e0539034b1d8791a7ac68c2f"


def unlocked():
    need(sha256((HERE / "budgets.md").read_bytes()).hexdigest() == EXTRA, "Secondary protocol")
    data = []
    for name in names():
        p = view(name).public()
        data.append(dict(view=digest(p), **characterize(p)))
    return dict(protocol=EXTRA, results=data)


def policy(panel, observe):
    # Start in the original order. A switch to a single objective can
    # happen once at most because each interval can only narrow.
    raw = panel.active()
    available = {r.key: r for r in raw}
    order = priority(panel, "normalized")[::-1]
    box = panel.bounds({})
    last = None
    changed = False
    queried = []
    while "?" in signs(box):
        if not changed and signs(box).count("?") == 1:
            j = signs(box).index("?")
            order = sorted(available, key=lambda k: (-available[k].width()[j], k), reverse=True)
            changed = True
        k = order.pop()
        r = available.pop(k)
        ans = observe(k)
        queried.append(k)
        last = list(box)
        need(len(ans) == 2, "Two responses")
        for j in (0, 1):
            need(type(ans[j]) is int and r.low[j] <= ans[j] <= r.high[j], "Unusable response")
            box[j] += ans[j] - r.low[j]
            box[j + 2] += ans[j] - r.high[j]
    return queried, last, box


def run(seal, out):
    agreed = unlocked()
    need(json.loads(seal.read_bytes()) == agreed, "Pre-inspection bound changed")
    rows = []
    seq = {}
    for info in agreed["results"]:
        name = info["name"]
        p = view(name)
        # Restore after checking all public bounds.
        a = answers(p)
        reads = []

        def observe(k):
            reads.append(k)
            return a[k]

        keys, prior, box = policy(p, observe)
        need(keys == reads and len(keys) == len(set(keys)), "Query log")
        active = [r.key for r in p.active()]
        visited = set(keys)
        test = first_proof(p, keys + [k for k in active if k not in visited], a.__getitem__)
        need(
            test["joint"] == len(keys) and test["prior"] == prior and test["proof"] == box,
            "Adaptive stop",
        )
        need(info["joint"] <= len(keys), "Lower bound")
        seq[name] = keys
        rows.append(
            dict(
                name=name,
                active=len(active),
                marginal=info["marginal"],
                shared=info["shared"],
                joint=info["joint"],
                fifth_excluded=int(5 * info["joint"] > len(active)),
                adaptive=len(keys),
                **box_fields(prior, "before_"),
                **box_fields(box, "end_"),
                queries=digest(keys),
            )
        )
    out.mkdir(parents=True, exist_ok=False)
    save(out / "adaptive.json", seq)
    csv_out(out / "budgets.csv", rows)
    record = dict(
        protocol=EXTRA,
        bounds=filehash(seal),
        cases=len(rows),
        sha256={f: filehash(out / f) for f in ("adaptive.json", "budgets.csv")},
    )
    save(out / "report.json", record)
    print(len(rows), "budgets", filehash(out / "report.json"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--seal", action="store_true")
    g.add_argument("--bounds", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.seal:
        save(a.out, unlocked())
        print("Masked bounds", filehash(a.out))
    else:
        run(a.bounds, a.out)


if __name__ == "__main__":
    main()
