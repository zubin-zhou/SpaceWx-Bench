"""Falsification tests for scenario coupling, certificates and feedback times."""

import json
import sys
from datetime import date
from itertools import combinations, product
from pathlib import Path
from random import Random

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from archive import DAY, HERE, HOURS, Archive, need
from decisions import History, annual_truth, boundary, issue
from enter import evaluate, read_case
from frontier import Episode, achieved, problem, single, verify
from menus import Report, action, actions, reports


def example(mode):
    return json.loads((HERE / (mode + ".json")).read_bytes())


def hostile():
    raw = (HERE / "example.json").read_bytes()
    labels, cases = read_case(raw)
    refused = []

    def reject(name, fn):
        try:
            fn()
        except ValueError:
            refused.append(name)
        else:
            raise ValueError(("Accepted", name))

    for mode in ("protect", "reverse"):
        expected = 2 if mode == "protect" else None
        stats, _ = evaluate(raw, mode, example(mode))
        need(
            stats["minimum"] == expected and set(stats["individual"].values()) == {1}, "Toy optima"
        )
    bad = {
        "missing nominal": lambda d: d["episodes"][0]["states"].pop(0),
        "incomplete subsets": lambda d: d["episodes"][0]["states"][1].update(late=["x", "y"]),
        "same file on two dates": lambda d: d["episodes"][1]["states"][1].update(late=["a"]),
        "repeated file": lambda d: d["episodes"][0]["states"][1].update(late=["a", "a"]),
        "repeated comparison": lambda d: d.update(names=["x", "x"]),
        "relabeled episode": lambda d: d["episodes"][0].update(id="two"),
        "duplicate alternative": lambda d: d["episodes"][0]["states"][1].update(late=[]),
        "non-integer losses": lambda d: d["episodes"][0]["states"][0].update(loss_sums=[1.5, 0]),
        "boolean losses": lambda d: d["episodes"][0]["states"][0].update(loss_sums=[True, 0]),
        "missing comparison": lambda d: d["episodes"][0]["states"][0].update(loss_sums=[1]),
        "nominal tie": lambda d: d["episodes"][0]["states"][0].update(loss_sums=[-1, 0]),
    }
    for label, mutate in bad.items():
        doc = json.loads(raw)
        mutate(doc)
        reject(label, lambda: evaluate(json.dumps(doc).encode(), "reverse"))
    reject("duplicate JSON key", lambda: read_case(b'{"episodes":[],"episodes":[],"names":[]}'))
    reject("wrong mode", lambda: evaluate(raw, "protect", example("reverse")))
    reject("other data", lambda: evaluate(raw + b"\n", "reverse", example("reverse")))
    for tag, witness in (
        ("unknown ID", ["a", "q"]),
        ("reused ID", ["a", "a"]),
        ("unprotected", ["a"]),
        ("no action", []),
    ):
        cert = example("protect")
        cert["certificate"]["witness"] = witness
        reject(tag, lambda: evaluate(raw, "protect", cert))
    cert = example("reverse")
    cert["certificate"]["witness"] = ["a", "b"]
    reject("tie advertised as reversal", lambda: evaluate(raw, "reverse", cert))
    for tag, w in (
        ("negative weight", [-1, 1]),
        ("no weight", [0, 0]),
        ("invalid bound", [1, 0]),
        ("short weight", [1]),
    ):
        cert = example("reverse")
        cert["certificate"]["exclude"] = dict(price=0, weights=w)
        reject(tag, lambda: evaluate(raw, "reverse", cert))
    reject(
        "incomplete proof",
        lambda: verify(
            problem(cases, [0, 1]), dict(witness=None, exclude=dict(branch="one", cases=["over"]))
        ),
    )
    reject(
        "unjustified budget",
        lambda: verify(problem(cases, [0, 1]), dict(witness=None, exclude="over")),
    )
    return refused


def exact(run_search=False):
    """Directly enumerate sets of pinned reports and all disjoint delay sets."""
    rng = Random(151202)
    count = checks = certified = 0
    while count < 48:
        groups = []
        names = []
        for i in range(3):
            keys = [str(i) + "a"] + ([str(i) + "b"] if rng.random() < 0.45 else [])
            names.extend(keys)
            alternatives = {}
            for k in range(len(keys) + 1):
                for s in combinations(keys, k):
                    alternatives[s] = tuple(rng.randint(-8, 8) for _ in range(3))
            groups.append(Episode(str(i), alternatives))
        nominal = [sum(e.states[()][j] for e in groups) for j in range(3)]
        if 0 in nominal:
            continue
        values = {}
        for options in product(*[list(x.states.items()) for x in groups]):
            files = frozenset(f for subset, _ in options for f in subset)
            margins = [
                sum(row[j] for _, row in options) * (1 if n > 0 else -1)
                for j, n in enumerate(nominal)
            ]
            values[files] = margins
        for pin in (False, True):
            task = problem(groups, [0, 1, 2], pin)
            oksets = []
            for files, margin in values.items():
                if pin:
                    reference = tuple(
                        min(row[j] for other, row in values.items() if not other & files)
                        for j in range(3)
                    )
                else:
                    reference = tuple(-t for t in margin)
                need(reference == achieved(task, files), "Exhaustive comparison")
                oksets.append((len(files), reference))
                checks += 1
            for k in range(3):
                n = min((n for n, r in oksets if r[k] > 0), default=None)
                need(n == single(task, k), "Marginal minimum")
            if run_search:
                from search import solve

                objective = min((n for n, r in oksets if min(r) > 0), default=None)
                need(verify(task, solve(task))["minimum"] == objective, "Joint minimum")
                certified += 1
        count += 1
    return dict(instances=count * 2, subsets=checks, solver=certified)


def causal(source):
    """Adversarially alter records beyond each tested cutoff, including their numerical fields."""
    raw = reports(source)
    all_views = actions(raw)
    annual = {y: annual_truth(source, boundary(y)) for y in (2024, 2025, 2026)}
    tested = patched = 0
    for h in HOURS:
        ref = list(issue(all_views, raw, h, annual))
        for target in ("2024-01-01", "2024-06-19", "2025-01-02", "2025-12-07", "2026-06-15"):
            t = date.fromisoformat(target)
            i = (t - date(2024, 1, 1)).days
            fence = ref[i]["decision"]
            modified = {
                day: r
                if r.release <= fence
                else Report(r.file, r.release, 999, {u: 777 for u in r.curve})
                for day, r in raw.items()
            }
            other = actions(modified)
            j = -1
            for j, row in enumerate(issue(other, modified, h, annual)):
                need(row == ref[j], "Future report affected an earlier forecast")
                tested += 1
                if j == i:
                    break
            need(j == i, "Prefix")
        for year in (2024, 2025, 2026):

            class Altered:
                def rows(self, name):
                    for r in source.rows(name):
                        if r["eligible_utc"] >= boundary(year):
                            r["flux"] = "withheld"
                        yield r

            need(annual_truth(Altered(), boundary(year)) == annual[year], "Annual fence")
            patched += 1
    # At the decision second an input is admissible. Feedback requires strict precedence.
    t = date(2025, 4, 2)
    today = {t: Report("a", "2025-04-02T23:00:00Z", 100, {t + DAY: 120})}
    exact_time = action(today, t + DAY, 21)
    need(exact_time.f == 120 and exact_time.latest == exact_time.clock, "Closed input cutoff")
    today[t] = Report("a", "2025-04-02T23:00:01Z", 100, {t + DAY: 120})
    need(not action(today, t + DAY, 21).current, "Late report")
    tied = History()
    tied.latest = exact_time.clock
    try:
        tied.send(exact_time, "C", exact_time.clock, {})
    except ValueError:
        return dict(prefix_predictions=tested, annual_mutations=patched, boundary_checks=3)
    raise ValueError("Feedback at the deadline was accepted")


if __name__ == "__main__":
    print(
        json.dumps(
            dict(
                negative=hostile(),
                exact=exact("--search" in sys.argv),
                causal=causal(Archive(HERE / "inputs.zip")),
            ),
            sort_keys=True,
        )
    )
