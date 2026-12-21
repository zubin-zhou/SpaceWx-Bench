"""Send prior data for one year at a time to a trusted local program and score all years.
Isolation flags prevent implicit imports. They do not prevent filesystem or network access.
"""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from acquire import keys, released, load_cells, read, need, save, sha
from submit import COLUMNS, parse, run as grade, NUMBER


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def check_reply(msg, y):
    need(
        type(msg) is dict
        and set(msg) == {"year", "p_D"}
        and type(msg["year"]) is int
        and msg["year"] == y,
        "Wrong year or reply fields",
    )
    p = msg["p_D"]
    need(isinstance(p, list) and len(p) == len(keys(y)), "Need one probability for each key")
    need(
        all(isinstance(d, str) and NUMBER.fullmatch(d) for d in p), "Return p_D as decimal strings"
    )
    return p


def no_repeat(args):
    obj = dict(args)
    need(len(obj) == len(args), "Repeated JSON field")
    return obj


def run(data, policy, player, out):
    data, policy, player, out = map(Path, (data, policy, player, out))
    player = player.resolve(strict=True)
    program = sha(player)
    sums, periods = load_cells(data)
    last = max(periods)
    meta = read(policy / "policy.json")
    need(sha(policy / "views.json") == meta["inputs"] and last == meta["last"], "History hash")
    views = read(policy / "views.json")
    need(set(views) == set(map(str, range(1980, last + 1))), "Years")
    out.mkdir(parents=True, exist_ok=False)
    f = out / "decisions.csv"
    with f.open("x", encoding="ascii", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(COLUMNS)
        for y in range(1980, last + 1):
            valid = released(sums, periods, y)
            need(
                hashlib.sha256(canonical(valid)).hexdigest() == views[str(y)],
                f"Wrong inputs for {y}",
            )
            args = canonical(dict(keys=[key[1:] for key in keys(y)], history=valid))
            working = out / "work" / str(y)
            working.mkdir(parents=True)
            msg = subprocess.run(
                [sys.executable, "-IBS", str(player)],
                cwd=working,
                input=args,
                stdout=subprocess.PIPE,
                check=True,
                timeout=120,
            )
            probs = check_reply(json.loads(msg.stdout, object_pairs_hook=no_repeat), y)
            for key, d in zip(keys(y), probs):
                writer.writerow([*key, valid["through_utc"], d])
    need(program == sha(player), "Player changed")
    count = len(parse(f, last))
    grade(SimpleNamespace(command="score", data=data, file=f, out=out / "evaluation"))
    save(
        out / "receipt.json",
        dict(
            program=program,
            views=meta["inputs"],
            decisions=sha(f),
            rows=count,
            scores=sha(out / "evaluation" / "scores.csv"),
        ),
    )
    with (out / "evaluation" / "scores.csv").open(encoding="ascii", newline="") as fp:
        print("1980 to 2025 | 48 to 24 h | tree")
        print("     task           n    your score            D            W")
        for r in csv.DictReader(fp):
            if (r["start"], r["last"], r["old"], r["new"], r["learner"]) == (
                "1980",
                "2025",
                "48",
                "24",
                "tree",
            ):
                print(
                    f"{r['task']:>10s} {r['n']:>10s} {float(r['score']):13.7f} {float(r['D']):12.7f} {float(r['W']):12.7f}"
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--player", type=Path, default=ROOT / "starter.py")
    p.add_argument("--data", type=Path, default=ROOT / "data")
    args = p.parse_args()
    run(args.data / "panel", args.data / "policy", args.player, args.out)
