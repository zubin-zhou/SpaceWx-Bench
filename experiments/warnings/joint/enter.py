"""Certify a participant's complete per-release loss tables without importing their code."""

import json
import sys
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from frontier import Episode, check_episodes, problem, require, single, verify


def clean(items):
    obj = dict(items)
    require(len(obj) == len(items), "Duplicate JSON key")
    return obj


def read_case(raw):
    doc = json.loads(raw, object_pairs_hook=clean)
    require(set(doc) == {"names", "episodes"}, "Expected comparison names and episodes")
    labels = doc["names"]
    require(
        type(labels) is list
        and labels
        and all(type(s) is str and s for s in labels)
        and len(labels) == len(set(labels)),
        "Unique comparison names",
    )
    require(type(doc["episodes"]) is list, "Episode list")
    series = []
    for group in doc["episodes"]:
        require(
            set(group) == {"id", "states"} and isinstance(group["id"], str) and group["id"],
            "Episode",
        )
        points = {}
        for r in group["states"]:
            require(set(r) == {"late", "loss_sums"}, "Option")
            require(type(r["late"]) is list and all(type(f) is str for f in r["late"]), "File keys")
            key = tuple(sorted(r["late"]))
            require(key not in points and len(key) == len(set(key)), "Duplicate state or file")
            val = r["loss_sums"]
            require(type(val) is list and len(val) == len(labels), "All columns required")
            points[key] = tuple(val)
        series.append(Episode(group["id"], points))
    check_episodes(series)
    return labels, series


def new(path, data):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(data, f, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")


def export(events, names, dest):
    new(
        dest,
        dict(
            names=names,
            episodes=[
                dict(
                    id=e.name,
                    states=[dict(late=list(k), loss_sums=list(v)) for k, v in e.states.items()],
                )
                for e in events
            ],
        ),
    )


def evaluate(case, mode, proof=None, search=False):
    labels, events = read_case(case)
    require(mode in ("protect", "reverse"), "Mode")
    p = problem(events, list(range(len(labels))), mode == "protect")
    identity = dict(mode=mode, sha256=sha256(case).hexdigest())
    results = dict(
        **identity,
        files=check_episodes(events),
        nominal=dict(zip(labels, p.nominal)),
        individual={label: single(p, j) for j, label in enumerate(labels)},
    )
    if search:
        require(proof is None, "Provide a proof or request a search")
        from search import solve

        proof = dict(**identity, certificate=solve(p))
    if proof is not None:
        require(
            set(proof) == {"mode", "sha256", "certificate"}
            and all(proof[k] == v for k, v in identity.items()),
            "Proof for different data or mode",
        )
        results.update(verify(p, proof["certificate"]))
    return results, proof


def run():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("case", type=Path)
    cli.add_argument("mode", choices=["reverse", "protect"])
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--verify", type=Path, metavar="PROOF")
    group.add_argument("--solve", type=Path, metavar="NEW_PROOF")
    args = cli.parse_args()
    cert = json.loads(args.verify.read_bytes(), object_pairs_hook=clean) if args.verify else None
    result, proof = evaluate(args.case.read_bytes(), args.mode, cert, args.solve is not None)
    if args.solve:
        new(args.solve, proof)
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    run()
