"""Run the participant example out of process, then try invalid submissions and toy cases."""

from argparse import ArgumentParser
import csv
import json
from itertools import product
from pathlib import Path
import random
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from participant import KEYS, VALUES, validate, candidates, score, frontier_2d
from matched import source, raised, panels, ranges, Panel
from archive import need, write, save
from frontier import problem, subsets, Episode, single, verify
from enter import evaluate, read_case


def run_cli(*args):
    subprocess.run([sys.executable, "-IBS", *args], check=True)


def failures(archive, submission, scratch, proofs):
    rows = list(candidates(archive))
    with submission.open(encoding="utf8", newline="") as f:
        one = next(csv.DictReader(f))
    tests = []

    def invalid(tag, changes, duplicate=False):
        candidate = dict(one)
        candidate.update(changes)
        temp = scratch / (tag + ".csv")
        write(temp, [candidate] * int(1 + duplicate))
        try:
            # Isolate the first key to distinguish invalid data from incompleteness.
            validate(rows if tag == "missing" else [rows[0]], temp)
        except ValueError:
            tests.append(tag)
        else:
            raise ValueError("Accepted " + tag)

    for tag, change in [
        ("missing", {}),
        ("duplicate", {}),
        ("archive", {"archive": "elsewhere"}),
        ("future", {"available_utc": "2099-05-01T00:00:00Z"}),
        ("slot", {"slot_utc": one["decision_utc"]}),
        ("digest", {"file_sha256": "0" * 64}),
        ("target", {"target_date": "2026-12-12"}),
        ("negative", {VALUES[0]: "-1"}),
        ("kp", {VALUES[4]: "28"}),
        ("probability", {"x_percent": "101"}),
        ("missing_bin", {VALUES[1]: ""}),
        ("fractional", {"x_percent": "50.0"}),
        ("nonfinite", {"x_percent": "NaN"}),
        ("extra", {"target_value": "42"}),
    ]:
        invalid(tag, change, tag == "duplicate")
    one_case = next(p for p in panels(archive) if p.name == "iem_2023-25")
    base = problem(one_case.events, (0, 1))
    cert = proofs["iem_2023-25_r0_all"]
    for name, broken in [
        ("repeated_report", dict(cert, witness=sorted([*cert["witness"], cert["witness"][0]]))),
        ("unknown_file", dict(cert, witness=["unknown"])),
        ("zero_weight", dict(cert, exclude=dict(price=0, weights=[0, 0]))),
        ("one_less", dict(cert, witness=cert["witness"][:-1])),
    ]:
        try:
            verify(base, broken)
        except ValueError:
            tests.append(name)
        else:
            raise ValueError("Accepted " + name)
    return tests


def toys():
    rng = random.Random(151215)
    checked = 0
    for trial in range(120):
        events = []
        for i in range(2 + trial % 4):
            keys = [str(i) + "a"] + ([str(i) + "b"] if (i + trial) % 4 == 0 else [])
            cases = {s: tuple(rng.randint(-6, 6) for _ in range(2)) for s in subsets(keys)}
            events.append(Episode("2025-01-0" + str(i + 1), cases))
        start = tuple(sum(e.states[()][j] for e in events) for j in range(2))
        if 0 in start:
            continue
        p = problem(events, (0, 1))
        stats = ranges(Panel("toy", 100, events, (0, 1), ("a", "b"), {}, set(), (1, 1)), start)
        for r in (0, 1, 2):
            q = raised(p, r)
            best = [None, None, None]
            windows = []

            def valid(states):
                delta = [sum(e.states[k][j] for k, e in zip(states, events)) for j in range(2)]
                return [2 * x * y < -r * x * x for x, y in zip(start, delta)]

            for states in product(*(e.states for e in events)):
                ok = valid(states)
                cost = sum(len(s) for s in states)
                for j, hit in enumerate([*ok, all(ok)]):
                    if hit and (best[j] is None or cost < best[j]):
                        best[j] = cost
            for a in range(len(events)):
                for b in range(a + 1, len(events) + 1):
                    blocked = [
                        max(e.states, key=len) if a <= k < b else () for k, e in enumerate(events)
                    ]
                    if all(valid(blocked)):
                        windows.append((sum(map(len, blocked)), b - a, a))
            need([single(q, j) for j in (0, 1)] == best[:2], "Per-column enumeration")
            w = frontier_2d(q, 10)
            need((len(w) if w else None) == best[-1], "Shared enumeration")
            need(
                stats[r]
                == [
                    len(windows),
                    min(windows, default=None),
                    min(((b, a, i) for a, b, i in windows), default=None),
                ],
                "Range enumeration",
            )
            checked += 1
    return checked


def example(inputs, proofs, out):
    out.mkdir(parents=True)
    data = source(inputs)
    official = {p.name: p for p in panels(data) if not p.name.startswith("radio")}
    schedule = list(candidates(data))
    need(len(schedule) == 7409 and set(schedule[0]) == set(KEYS + VALUES), "Input view")
    view = out / "features.csv"
    write(view, schedule)
    result = {}
    for kind in ("copy", "coarse", "constant"):
        target = out / (kind + ".csv")
        run_cli(HERE / "example.py", view, target, "--mode", kind)
        records = score(data, target, out / kind)
        need(len(records) == 4, "Period grid")
        result[kind] = []
        for r in records:
            key = r["panel"]
            path = out / kind / (key + ".json")
            _, cases = read_case(path.read_bytes())
            ref = official[key]
            need(len(cases) == len(ref.events) == r["scheduled"], "Schedule")
            if kind == "constant":
                need(
                    r["status"] == "nominal tie"
                    and all(not any(y) for e in cases for y in e.states.values()),
                    "No-impact control",
                )
            else:
                same = kind == "copy"
                if same:
                    need(cases == ref.events, "Original alternatives")
                check, _ = evaluate(path.read_bytes(), "reverse")
                need(
                    list(check["individual"].values()) == [r["kp_files"], r["x_files"]]
                    and list(check["nominal"].values()) == [r["kp_sum"], r["x_sum"]],
                    "Transfer",
                )
                need(r["status"] == "exact", "Unresolved example")
                amount = verify(
                    problem(cases, (0, 1)), proofs[key + "_r0_all" if same else key + "_coarse"]
                )["minimum"]
                need(r["joint"] == amount, "Proof and dynamic program disagree")
            result[kind].append({k: v for k, v in r.items() if k != "witness"})
    result["invalid"] = failures(data, out / "copy.csv", out, proofs)
    result["toy_cases"] = toys()
    save(out / "exercise.json", result)
    print(
        "Participant replay",
        len(schedule),
        "eligible rows,",
        len(result["invalid"]),
        "rejections,",
        result["toy_cases"],
        "small enumeration checks",
    )


if __name__ == "__main__":
    ap = ArgumentParser(description=__doc__)
    for k in ("inputs", "proofs", "coarse", "out"):
        ap.add_argument(k, type=Path)
    args = ap.parse_args()
    proofs = json.loads(args.proofs.read_bytes())
    extra = json.loads(args.coarse.read_bytes())
    need(proofs.keys().isdisjoint(extra), "Duplicate proof key")
    example(args.inputs, proofs | extra, args.out)
