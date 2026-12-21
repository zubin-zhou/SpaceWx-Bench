"""Refit nothing. Vary the order of each family's validation candidates."""
import argparse
import csv
from itertools import combinations, permutations, product
from pathlib import Path
import sys

STUDY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDY))
from run import Panel, STRATEGIES, SEEDS, bounds, delta, negative, periods, status
from losses import PAIRS, menu

FAMILIES = ("ridge", "boost", "mlp", "resnet")
BUDGETS = (2, 4, 6)
DEFAULT = {2: "1", 4: "12", 6: "012"}


def read_table(name):
    with (STUDY / "results" / name).open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def write_table(path, rows):
    with path.open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def select_pairs(task, validation):
    """Use the original tie order. A seed uses the same menu as its peers."""
    values = {r["candidate"]: r for r in validation if r["task"] == task}

    def choose(group, seed, levels, criterion):
        eligible = [
            m for m in menu(PAIRS[group], seed, 6)
            if m[-1] in levels[m.split("_")[0]]
        ]
        return min(eligible, key=lambda m: float(values[m][criterion]))

    selected = {}
    for criterion in STRATEGIES:
        for budget in BUDGETS:
            subsets = ["".join(c) for c in combinations("012", budget // 2)]
            for sets in product(subsets, repeat=4):
                levels = dict(zip(FAMILIES, sets))
                classic = (choose(0, 0, levels, criterion),)
                neural = tuple(choose(1, seed, levels, criterion) for seed in SEEDS)
                selected[criterion, budget, sets] = classic, neural
    return selected


def evaluate(panel, pair):
    raw, problem, scale = delta(panel, pair)
    cap = panel.n * 5 // 100
    low, left = bounds(problem, [cap], (2,))[cap, 2]
    neg_high, right = bounds(negative(problem), [cap], (2,))[cap, 2]
    high = -neg_high
    for mask, score in [(left, low), (right, high), ((), problem.gain)]:
        if len(mask) > cap or sum(i - 1 not in mask for i in mask) > 2:
            raise ValueError("Invalid missing-file list")
        panel.replay(raw, mask, score)
        actual = panel.measure(pair[1], mask) - panel.measure(pair[0], mask)
        if abs(actual - score / scale) >= len(panel.y) * 1.1e-12:
            raise ValueError("Unrounded replay disagrees with the integer score")
    return dict(
        nominal=problem.gain / scale, low=low / scale, high=high / scale,
        status=status(problem.gain, low, high),
        low_indices=" ".join(map(str, left)), high_indices=" ".join(map(str, right)),
    )


def transitions(label, rows):
    """Each order visits a nested sequence of three candidate sets."""
    paths = []
    for perm in product(permutations("012"), repeat=4):
        paths.append({
            b: rows[b, tuple("".join(sorted(p[: b // 2])) for p in perm)]
            for b in BUDGETS
        })
    for start, end in [(2, 4), (4, 6), (2, 6)]:
        pairs = [(p[start], p[end]) for p in paths]
        yield dict(
            **label, start=start, end=end, orders=len(paths),
            neural_to_classic=sum(x["nominal"] < 0 < y["nominal"] for x, y in pairs),
            classic_to_neural=sum(y["nominal"] < 0 < x["nominal"] for x, y in pairs),
            preserved_to_reversible=sum(
                x["status"] == "preserved" and y["status"] == "reversal" for x, y in pairs
            ),
            reversible_to_preserved=sum(
                x["status"] == "reversal" and y["status"] == "preserved" for x, y in pairs
            ),
        )


def main(out):
    out.mkdir(parents=True)
    reference = {
        (r["task"], r["period"], r["strategy"], int(r["budget"])): r
        for r in read_table("ranges.csv")
        if (r["mode"], r["runs"], r["percent"]) == ("primary", "2", "5")
    }
    validation = read_table("validation.csv")
    rows, counts, changes = [], [], []
    checked = distinct = 0
    for task in ("KP", "D4", "D5", "D6"):
        winners = select_pairs(task, validation)
        for period in periods(task)[1:]:
            panel = Panel(task, period, STUDY / "bank")
            cache = {}
            for strategy in STRATEGIES:
                label = dict(task=task, period=period, strategy=strategy)
                by_menu = {}
                for (criterion, b, sets), pair in winners.items():
                    if criterion != strategy:
                        continue
                    if pair not in cache:
                        cache[pair] = evaluate(panel, pair)
                    row = dict(
                        **label, budget=b, **dict(zip(FAMILIES, sets)),
                        classic=pair[0][0], neural="|".join(pair[1]), **cache[pair],
                    )
                    if sets == (DEFAULT[b],) * 4:
                        ref = reference[task, period, strategy, b]
                        if any(str(row[k]) != ref[k] for k in (
                            "classic", "neural", "status", "nominal", "low", "high"
                        )):
                            raise ValueError(f"Reference differs for {label}, budget {b}")
                        checked += 1
                    rows.append(row)
                    by_menu[b, sets] = row
                for b in BUDGETS:
                    group = [r for (budget, _), r in by_menu.items() if budget == b]
                    counts.append(dict(
                        **label, budget=b, menus=len(group),
                        pairs=len({(r["classic"], r["neural"]) for r in group}),
                        neural_ahead=sum(r["nominal"] < 0 for r in group),
                        can_flip=sum(r["status"] == "reversal" for r in group),
                        min_nominal=min(r["nominal"] for r in group),
                        max_nominal=max(r["nominal"] for r in group),
                    ))
                changes.extend(transitions(label, by_menu))
            distinct += len(cache)
            print(task, period, len(cache), "distinct comparisons", flush=True)
    if (checked, distinct, len(rows), len(counts), len(changes)) != (63, 404, 3423, 63, 63):
        raise ValueError("Incomplete reference run")
    for name, table in [("orders", rows), ("counts", counts), ("changes", changes)]:
        write_table(out / (name + ".csv"), table)
    print("Matched all 63 primary references")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="A new output directory")
    main(parser.parse_args().out)
