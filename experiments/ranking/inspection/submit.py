"""Export one masked panel or evaluate a complete priority list.

The analyst should work with only the exported file and the stand-alone
template. A submitted JSON priority is data. No submitted code is run.
"""

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cases import SPEC, answers, digest, names, view
from proof import complete, first_proof, need, signs


def unique(pairs):
    obj = dict(pairs)
    need(len(pairs) == len(obj), "Duplicate JSON field")
    return obj


def parse(path):
    return json.loads(path.read_text(encoding="utf8"), object_pairs_hook=unique)


def validate(panel, request):
    need(
        isinstance(request, dict) and set(request) == {"view", "order"},
        "Expected view and order only",
    )
    need(request["view"] == digest(panel.public()), "Different panel")
    complete(panel, request["order"])
    return request["order"]


def score(panel, request):
    order = validate(panel, request)
    response = answers(panel)
    accessed = []

    def observe(k):
        accessed.append(k)
        return response[k]

    result = first_proof(panel, order, observe)
    n = result["joint"]
    need(order[:n] == accessed, "Non-prefix query")
    return dict(
        name=panel.name,
        protocol=SPEC,
        view=request["view"],
        submission=digest(request),
        metrics=panel.metrics,
        denominators=panel.scale,
        active=len(order),
        records=len(panel.records),
        inspected=accessed,
        signs=signs(result["proof"]),
        **result,
    )


def save(path, obj):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(
            obj, stream, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":")
        )
        stream.write("\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--name", required=True, help="e.g. time_total/2026/23")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument(
        "--export", action="store_true", help="Provide this file alone to the priority function"
    )
    g.add_argument("--score", type=Path, metavar="ORDER")
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    need(args.name in names(), "Expected one of " + ", ".join(names()))
    panel = view(args.name)
    if args.export:
        data = panel.public()
        save(args.out, data)
        print("View", digest(data), len(panel.records), "rows", len(panel.active()), "active")
    else:
        report = score(panel, parse(args.score))
        save(args.out, report)
        print(panel.name, report["signs"], report["joint"], "of", report["active"], "active")


if __name__ == "__main__":
    main()
