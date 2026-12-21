"""Independent envelope and service-level checks from input records and per-budget sums."""

import csv
import io
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
COMPARISONS = {
    "direction": ("x", "direction"),
    "capped": ("x", "capped"),
    "raw": ("x", "raw"),
    "mid": ("x", "mid"),
    "trend": ("x", "trend"),
    "vs_mid": ("mid", "direction"),
    "vs_trend": ("trend", "direction"),
}


def rows(z, name):
    return list(csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf8")))


def check_products(predictions, folder):
    with ZipFile(HERE / "inputs.zip") as z:
        channels = defaultdict(lambda: defaultdict(dict))
        for row in rows(z, "events.csv"):
            group, d = row["group"], row["day"]
            if group not in ("DAYPRE", "3HRCON") or row["status"] != "ready":
                continue
            assert all(d + "T00:00:00Z" <= row[k] < d + "T23:00:00Z" for k in ("stamp", "second"))
            channels[d][group][row["key"]] = row
        truth = {r["day"]: 2 * int(r["flux"]) for r in rows(z, "target.csv") if r["flux"]}
    with ZipFile(predictions / "issued.zip") as z:
        originals = defaultdict(list)
        for r in rows(z, "N24-base.csv"):
            originals[r["day"]].append(r)
    with ZipFile(predictions / "editions.zip") as z:
        cases = rows(z, "choices.csv")
        keyed = {(r["day"], r["step"], r["obs"], r["pred"]): r for r in cases}
    assert len(cases) == len(keyed)
    with (folder / "version_choices.csv").open(encoding="utf8") as f:
        evidence = {(r["screen"], r["pair"], r["day"]): r for r in csv.DictReader(f)}
    with (folder / "editions.csv").open(encoding="utf8") as f:
        summaries = list(csv.DictReader(f))
    # Recompute every possible split input. The old history and calendar
    # come from the separately verified control.
    values = defaultdict(dict)
    for d, group in originals.items():
        assert len({r["active"] for r in group}) == 1
        for i, left in channels[d]["3HRCON"].items():
            x = int(left["x"])
            for j, right in channels[d]["DAYPRE"].items():
                fl = [int(right[f"f{k}"]) for k in range(1, 4)]
                option = []
                for row in group:
                    n = row["step"]
                    entry = keyed.pop((d, n, i, j))
                    f = fl[int(n) - 1]
                    last = int(row["prior"] or x)
                    half = x + f
                    rule = half if last == x else 2 * (max(x, f) if last < x else min(x, f))
                    estimates = {
                        "x": 2 * x,
                        "direction": rule,
                        "mid": half,
                        "raw": 2 * f,
                        "capped": x + sorted((x - 3, f, x + 3))[1],
                        "trend": 3 * x - last,
                    }
                    assert all(v == int(entry[key]) for key, v in estimates.items())
                    assert entry["target"] == row["target"] and int(entry["minimum"]) == min(
                        [x] + fl
                    )
                    option.append(estimates)
                values[d][i, j] = (min([x] + fl), option)
    assert not keyed and len(summaries) == 42
    for r in summaries:
        low_limit = {"last": 0, "nonzero": 1, "floor40": 40}[r["screen"]]
        left, right = COMPARISONS[r["pair"]]
        joint_min = joint_max = loose_min = loose_max = common = days = n = original = different = (
            multiple
        ) = 0
        for d, group in originals.items():
            choices = {k: c for k, (v, c) in values[d].items() if v >= low_limit}
            if r["scope"] == "common" and (not choices or group[0]["active"] == "0"):
                continue
            n += len(group)
            days += 1

            def diff(row, v):
                y = truth[row["target"]]
                return abs(int(v[left]) - y) - abs(int(v[right]) - y)

            original += sum(diff(row, row) for row in group)
            if not choices:
                continue
            common += 1
            # Accumulate each lead first. The admissible choices are then
            # intersected by identical source keys over this entire date.
            sums = dict.fromkeys(choices, 0)
            for step, row in enumerate(group):
                scores = [diff(row, value[step]) for value in choices.values()]
                loose_min += min(scores)
                loose_max += max(scores)
                for opt, g in zip(choices, scores, strict=True):
                    sums[opt] += g
            if len(choices) > 1:
                multiple += 1
                if r["scope"] == "calendar":
                    p = evidence.pop((r["screen"], r["pair"], d))
                    assert (
                        sums[p["low_obs"], p["low_vector"]] == int(p["min2"]) == min(sums.values())
                    )
                    assert (
                        sums[p["high_obs"], p["high_vector"]]
                        == int(p["max2"])
                        == max(sums.values())
                    )
                    assert int(p["common"]) == int(group[0]["active"]) and int(p["pairs"]) == len(
                        sums
                    )
            different += len(set(sums.values())) > 1
            joint_min += min(sums.values())
            joint_max += max(sums.values())
        assert all(
            int(r[k]) == v
            for k, v in {
                "uses": n,
                "days": days,
                "available": common,
                "multiple": multiple,
                "different": different,
                "rsga2": original,
                "lowest2": joint_min,
                "highest2": joint_max,
                "relaxed_lo2": loose_min,
                "relaxed_hi2": loose_max,
            }.items()
        )
        for k, v in {
            "rsga": original,
            "lowest": joint_min,
            "highest": joint_max,
            "width": joint_max - joint_min,
            "change_lo": joint_min - original,
            "change_hi": joint_max - original,
        }.items():
            assert abs(float(r[k]) - float(Fraction(v, 2 * n))) <= 5.01e-9
    assert not evidence
    return dict(candidate_predictions=len(cases), version_ranges=len(summaries))


def check_margins(folder):
    with (folder / "margins.csv").open(encoding="utf8") as f:
        summaries = list(csv.DictReader(f))
    changes = defaultdict(lambda: defaultdict(dict))
    total = 0
    with ZipFile(folder / "curves.zip") as z:
        for r in summaries:
            n = int(r["files"])
            max_width = max_proxy = -1
            active = False
            grid = {n * k // 100: k for k in (0, 1, 5, 10, 25, 100)}
            for i, point in enumerate(rows(z, r["panel"] + "/" + r["pair"] + "/complete.csv")):
                total += 1
                a, b, c = map(lambda k: int(point[k + "_gain2"]), ["file", "month", "month_x"])
                width = max(0, min(a, a - b))
                max_proxy = max(max_proxy, max(0, min(a, a - c)))
                if width > max_width:
                    max_width = width
                    pos = i
                    assert int(r["first_k"]) >= i
                    best = (a, b)
                if i in grid:
                    assert abs(float(r["at_" + str(grid[i])]) - width / (6 * n)) <= 5.01e-9
                conflict = b <= 0 < a
                if active != conflict:
                    changes[r["pair"]][Fraction(i, n)][r["panel"]] = conflict
                    active = conflict
            assert i == n and not active and pos == int(r["first_k"])
            for k, v in zip(
                ["widest", "with_reading", "linked_at_k", "month_at_k"],
                [max_width, max_proxy, *best],
                strict=True,
            ):
                assert abs(float(r[k]) - v / (6 * n)) <= 5.01e-9
    with (folder / "overlap.csv").open(encoding="utf8") as f:
        groups = list(csv.DictReader(f))
    for row in groups:
        active = set()
        record = set()
        first = Fraction(0)
        for t, updates in sorted(changes[row["pair"]].items()):
            for panel, v in updates.items():
                if v:
                    active.add(panel)
                else:
                    active.remove(panel)
            if len(active) > len(record):
                first = t
                record = active.copy()
        assert (
            not active
            and record == set(row["names"].split())
            and first == Fraction(row["first_rate"])
        )
        assert len(record) == int(row["panels"])
    assert len(groups) == 7 and len(summaries) == 35
    return dict(rate_families=len(groups), margin_points=total)
