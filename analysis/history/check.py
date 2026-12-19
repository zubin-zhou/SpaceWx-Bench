"""Verify the history study with Python 3.11 and the standard library."""
import csv
import hashlib
import math
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
YEARS = ("2025", "2026")


def rows(name):
    with (DATA / (name + ".csv")).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def ints(record, names):
    return tuple(int(record[n]) for n in names.split())


def close(a, b):
    if not math.isclose(float(a), float(b), rel_tol=0, abs_tol=1e-10):
        raise ValueError(f"Different values {a} and {b}")


def holm(group, size):
    assert len(group) == size
    last = 0
    for j, r in enumerate(sorted(group, key=lambda x: float(x["p"]))):
        p = float(r["p"])
        assert 0 <= p <= 1
        last = min(1, max(last, (size - j) * p))
        close(last, r["adjusted"])
    return [r for r in group if float(r["adjusted"]) <= .05]


def model(r):
    return r["product"], r["family"], r["arm"]


def editions():
    files = rows("input_manifest")
    assert len(files) == len({r["file"] for r in files}) == 154
    assert sorted(Counter(r["product"] for r in files).values()) == [16, 46, 46, 46]
    annual = rows("annual")
    assert len(annual) == 8 and sum(int(r["reissued"]) for r in annual) == 20792
    assert all(r["available"] < r["cutoff"] and float(r["max_error"]) == 0 for r in annual)
    inventory = rows("inventory")
    assert sum(int(r["double"]) for r in inventory) == 258
    assert sum(int(r["conflicts"]) for r in inventory) == 252
    coverage = {r["product"]: ints(r, "calls complete") for r in rows("coverage")
                if ints(r, "split h") == (2, 24)}
    assert coverage["A"] == (4840, 4370) and coverage["Q"] == (4840, 3833)
    assert len(rows("fits")) == 24
    for r in rows("fits"):
        candidates = [r[f"candidate_{i}"].split() for i in (1, 2, 3)]
        best = min(candidates, key=lambda x: float(x[1]))
        close(best[1], r["valid"])
        close(best[0], r["choice"])
    print("D7 inputs    20,792 calls, 8 annual fits, 24 downstream selections")


def probabilities():
    loss = {(model(r), r["year"], r["h"]): float(r["brier"]) for r in rows("brier")}

    def gain(product, family, old, new, year="all", lead="24"):
        return (loss[(product, family, old), year, lead]
                - loss[(product, family, new), year, lead])

    for span in ("14", "28", "56"):
        main = [r for r in rows("gains") if r["span"] == span]
        changes = [r for r in rows("source_change") if r["span"] == span]
        assert not holm(main, 12)
        assert len({(r["product"], r["family"], r["reference"]) for r in main}) == 12
        for r in main:
            arms = r["reference"], r["entry"]
            assert arms in (("B", "R"), ("S", "SR"))
            args = (r["product"], r["family"], *arms)
            close(gain(*args), r["gain"])
            assert all(gain(*args, yr) < 0 for yr in YEARS + ("all",))
            assert gain(*args, lead="48") < 0
            if span == "28":
                assert float(r["lo"]) < 0 < float(r["hi"])
        passed = holm(changes, 6)
        assert [(r["family"], r["arm"]) for r in passed] == (
            [("Ridge", "S")] if span == "56" else [])
        for r in changes:
            args = r["family"], "B", r["arm"]
            close(gain("Q", *args) - gain("A", *args), r["gain"])
    b = loss[("Q", "Ridge", "B"), "all", "24"]
    r = loss[("Q", "Ridge", "R"), "all", "24"]
    print(f"D7 Brier     {b:.6f} to {r:.6f} / 0/12 history and 0/6 source tests at 28 days")


def comparisons():
    block = defaultdict(list)
    for r in rows("block_sums"):
        block[r["task"], r["panel"], r["span"]].append(r)
    accepted = set()
    for span in ("14", "28", "56"):
        group = [r for r in rows("interaction") if r["span"] == span]
        passed = holm(group, 13)
        assert len(passed) == 5 and sum(int(r["opposite"]) for r in group) == 5
        current = {(r["task"], r["panel"]) for r in passed}
        assert not accepted or accepted == current
        accepted = current
        assert {r["task"] for r in passed if int(r["opposite"])} == {"D1", "D4"}
        for r in group:
            orbit = r["task"] == "D3"
            parts = block[r["task"], r["panel"], "0" if orbit else span]
            assert len(parts) == int(r["blocks"])

            def loss(col):
                if orbit:
                    v = sum(float(s[col]) / int(s["n"]) for s in parts) / len(parts)
                else:
                    v = sum(float(s[col]) for s in parts) / sum(int(s["n"]) for s in parts)
                return math.sqrt(v) if r["metric"].startswith("RMSE") else v

            ridge = loss("a") - loss("c")
            tree = loss("b") - loss("d")
            close(ridge, r["ridge"])
            close(tree, r["tree"])
            close(tree - ridge, r["gain"])
            assert (ridge * tree < 0) == bool(int(r["opposite"]))
            assert int(r["stable"]) == int((r["task"], r["panel"]) in accepted)
    print("Seven tasks  5/13 gain differences pass Holm, including 2/5 opposite signs")


def events():
    thresholds = {model(r): r for r in rows("thresholds")}
    assert len(thresholds) == 48
    for r in thresholds.values():
        negative, cap, used = ints(r, "negative cap used")
        assert cap == negative // 20 == 127 and 0 <= used <= cap
    notices = defaultdict(list)
    for r in rows("notice"):
        for yr in (r["year"], "all"):
            for k in thresholds:
                notices[k, r["rule"], yr].append(int(r["_".join(k)]))
    svc = {(model(r), r["rule"], r["year"]): r for r in rows("services")}
    assert len(svc) == len(notices) == 432
    for k, hours in notices.items():
        n, hits, false, u, total = ints(svc[k], "n hits false_h u48 total_notice_h")
        assert all(v == 0 or (12 <= v <= 48 and v % 3 == 0) for v in hours)
        assert len(hours) == n and sum(hours) == total and sum(v > 0 for v in hours) == hits
        assert u == 48 * hits - false and false % 3 == 0
    effects = {}
    for r in rows("event_effects"):
        k = model(r), r["rule"], r["year"]
        base = (r["product"], "Ridge", "B"), *k[1:]
        f = int(svc[base]["false_h"]) - int(svc[k]["false_h"])
        a, b = notices[k], notices[base]
        pairs = list(zip(a, b, strict=True))
        added = sum(y == 0 < x for x, y in pairs)
        lost = sum(x == 0 < y for x, y in pairs)
        dh = added - lost
        assert (added, lost, dh, f, 48 * dh + f, sum(a) - sum(b)) == ints(
            r, "added lost net_hits saved_h u48_change lead_hours_change")
        effects[k] = r
    comparisons = rows("scalar_control")
    for r in comparisons:
        q = r["product"]
        base = (q, "Ridge", "S"), r["rule"], r["year"]
        rich = (q, "Ridge", "R"), r["rule"], r["year"]
        h = int(svc[rich]["hits"]) - int(svc[base]["hits"])
        f = int(svc[rich]["false_h"]) - int(svc[base]["false_h"])
        assert (h, -f, 48 * h - f) == ints(r, "net_hits saved_h u48_change")
        if (q, *rich[1:]) == ("Q", "any", "all"):
            assert (h, f, 48 * h - f) == (14, 90, 582)
            assert (float(r["u48_change_lo"]), float(r["u48_change_hi"])) == (261., 909.)
            assert all(int(thresholds[k[0]]["used"]) == 126 for k in (base, rich))
    assert len(comparisons) == 36
    example = {r["onset"]: ints(r, "Q_Ridge_B Q_Ridge_S Q_Ridge_R")
               for r in rows("notice") if r["rule"] == "any"}
    assert example["2025-04-21T12:00:00Z"] == (0, 0, 48)
    assert example["2026-06-05T12:00:00Z"] == (21, 21, 0)
    for r in rows("source_event_change"):
        def observed(src):
            k = (src, "Ridge", r["arm"]), "any", r["year"]
            return ints(effects[k], "net_hits saved_h u48_change lead_hours_change")
        delta = tuple(a - b for a, b in zip(observed(r["new"]), observed(r["old"])))
        assert delta == ints(r, "hits saved_false_h u48 notice_h")
    family = rows("event_family")
    for r in family:
        h, f, u = ints(effects[model(r), "any", "all"], "net_hits saved_h u48_change")
        assert (h, -f, u) == ints(r, "hits false_h delta_u48")
    assert {model(r) for r in holm(family, 12)} == {
        ("Q", "Ridge", "R"), ("Q", "Ridge", "SR")}
    assert ints(effects[("Q", "Ridge", "R"), "any", "all"],
                "added lost saved_h u48_change") == (17, 2, -123, 597)
    assert ints(effects[("Q", "Ridge", "R"), "first", "all"], "net_hits") == (9,)
    assert ints(effects[("Q", "Ridge", "R"), "quiet24", "all"], "net_hits") == (8,)
    by_lead = {(r["model"], r["leads"]): r for r in rows("lead_decomposition")}
    for arm, expected in (("B", (20, 18, 15)), ("R", (23, 28, 13))):
        h24, h48, joint = [int(by_lead[arm, k]["hits"]) for k in ("24", "48", "joint")]
        assert (h24, h48, h24 + h48 - joint) == expected
        assert ints(by_lead[arm, "joint"], "hits false_h u48") == ints(
            svc[("Q", "Ridge", arm), "any", "all"], "hits false_h u48")
    assert all(int(r["draws"]) == 5000 for r in rows("conditional"))
    print("R1 warnings  23 to 38 hits (+17, -2), +123 false hours, +597 utility hours")
    print("Lead union   20 + 18 - 15 = 23 and 23 + 28 - 13 = 38")
    return svc


def outages(svc):
    aligned = rows("option_alignment")
    assert len(aligned) == 16
    assert all(ints(r, "option_count primary identical_input") == (29868, 12507, 26141)
               and float(r["max_diff"]) == 0 for r in aligned)
    calendar = {(r["year"], int(r["file_index"])): r for r in rows("linked_files")}
    assert Counter(yr for yr, _ in calendar) == {"2025": 662, "2026": 542}

    def legal(yr, text):
        indices = list(map(int, text.split()))
        assert indices == sorted(set(indices))
        assert len(indices) <= (33 if yr == "2025" else 27)
        assert all((yr, i) in calendar for i in indices)
        assert sum(i - 1 not in indices or calendar[yr, i - 1]["new_run_after"] == "1"
                   for i in indices) <= 2
        return len(indices)

    reached = defaultdict(dict)
    for r in rows("linked_witnesses"):
        yr, obj = r["year"], r["objective"]
        assert legal(yr, r["file_ids"]) == int(r["count"])
        a, b, f, g = ints(r, "forecast_h reference_h forecast_false_h reference_false_h")
        h, u = a - b, 48 * (a - b) - (f - g)
        assert (h, f - g, u) == ints(r, "delta_h delta_false_h delta_u")
        assert int(r["endpoint"]) == (h if obj == "H" else u)
        reached[model(r), obj, yr][r["side"]] = int(r["endpoint"])
    assert len(reached) == 56
    for r in rows("linked_bounds"):
        yr, obj = r["year"], r["objective"]
        sel = YEARS if yr == "all" else (yr,)
        ends = tuple(sum(reached[model(r), obj, y][s] for y in sel) for s in ("low", "high"))
        assert ends == ints(r, "lo hi")
        col = "hits" if obj == "H" else "u48"
        a = svc[model(r), "any", yr]
        b = svc[(r["product"], "Ridge", "B"), "any", yr]
        assert ends[0] <= int(r["intact"]) == int(a[col]) - int(b[col]) <= ends[1]
    for yr, limits in zip(YEARS, [(6, 11, 210, 489), (1, 6, 24, 264)], strict=True):
        assert tuple(reached[("Q", "Ridge", "R"), obj, yr][side] for obj in ("H", "U")
                     for side in ("low", "high")) == limits
    print("Shared loss  +6 to +11 hits in 2025 and +1 to +6 in 2026, 112 endpoints checked")
    return legal


def solver(legal):
    pairs = rows("method_pairs")
    assert len(pairs) == 660
    for r in rows("methods"):
        name = r["method"]
        sub = [x for x in pairs if (x["runs"], x["metric"]) == (r["runs"], r["metric"])]
        assert len(sub) == int(r["compared"]) == 110
        match = lead = both = flip = missed = 0
        errors = []
        for x in sub:
            low, high = ints(x, "low high")
            prefix = name + "_" if name != "minimum" else ""
            l, h = int(x[prefix + "low"]), int(x[prefix + "high"])
            if name == "greedy":
                assert low <= l <= h <= high
            else:
                assert l <= low <= high <= h
            lead += int(l > 0 or h < 0)
            match += int(low == l) + int(high == h)
            both += int((low, high) == (l, h))
            flip += int(low < 0 < high)
            missed += int(low < 0 < high and not l < 0 < h)
            errors.extend([abs(low - l), abs(high - h)])
        assert (match, both, flip) == ints(r, "matched_endpoints both reversals")
        close(max(errors), r["max_error"])
        close(sum(errors) / len(errors), r["endpoint_mae"])
        if name == "greedy":
            assert missed == int(r["missed"]) and not r["leads"]
        else:
            assert lead == int(r["leads"])
    def pair(r):
        return r["metric"], r["period"], r["a"], r["b"]
    two = {pair(r): r for r in pairs if r["runs"] == "2"}
    endpoints = rows("endpoints")
    assert len(endpoints) == 440
    for r in endpoints:
        h, f, u = ints(r, "delta_hits delta_false_h delta_u48")
        legal(r["period"], r["files"])
        assert u == 48 * h - f
        assert int(r["value"]) == int(two[pair(r)][r["side"]]) == (h if r["metric"] == "H" else u)
    assert ints(two["U", "2026", "residual", "tab"], "segment_high high") == (162, 159)
    assert sum(int(r["pairs"]) for r in rows("reverse_dp")) == 238
    assert all(abs(float(r["score"]) - float(r["reference"])) < 1e-9
               for r in rows("reference_check"))
    print("Methods      660 pair comparisons, 440 two-run endpoints, saved reverse checks for 238 intervals")


def main():
    if not __debug__:
        raise RuntimeError("Use normal Python without -O")
    for line in (HERE / "SHA256SUMS").read_text(encoding="utf8").splitlines():
        digest, filename = line.split("  ", 1)
        actual = hashlib.sha256((HERE / filename).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        if digest != actual:
            raise ValueError(f"Changed file {filename}")
    editions()
    probabilities()
    comparisons()
    solver(outages(events()))
    print("Passed. These are offline arithmetic checks of saved results.")


if __name__ == "__main__":
    main()
