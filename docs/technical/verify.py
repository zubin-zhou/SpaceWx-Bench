"""Print aggregate cross-checks for Appendices C-F. Standard Python, full checkout."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def rows(path, **filters):
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as stream:
        return [r for r in csv.DictReader(stream)
                if all(r[k] == str(v) for k, v in filters.items())]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def model_checks():
    data = "analysis/matched/results/"
    direct = rows(data + "d2_direct.csv", days=28, scope="all")
    require(len(direct) == 1, "D2 pooled contrast")
    item = direct[0]
    stats = [float(item[k]) for k in ("contrast", "lo", "hi", "p")]
    require(round(float(item["older_tree"]) - float(item["newer_ridge"]), 9)
            == round(stats[0], 9), "D2 cancellation")
    print("Table 13 | D2 older tree minus newer ridge, limits, p", *[round(x, 4) for x in stats])
    flux = rows(data + "d6_scores.csv", year="all")
    by_lead = {r["lead"]: r for r in flux}
    require(set(by_lead) == {"all", "21", "45", "69"} and len(flux) == 4, "D6 leads")
    require(all(int(r["n_dates"]) == 1004 for r in flux), "D6 dates")
    print("Table 17 | MAE in sfu, 21 h, 45 h, 69 h, mean")
    for target in ("level", "change"):
        for model in ("ridge", "lstm", "cnn"):
            k = model + "_" + target
            values = [float(by_lead[lead][k]) for lead in ("21", "45", "69", "all")]
            require(abs(sum(values[:3]) / 3 - values[3]) < 1e-9, k)
            print(k, *[f"{v:.3f}" for v in values])


def service_checks():
    base = "analysis/primary/results/gap_services.csv"
    ref = rows(base, task="R1", fit="pooled", year=2026, service="linear")
    score = {r["metric"]: float(r["intact"]) for r in ref}
    require(48 * score["H"] - score["F"] == score["U"] == 84, "R1 Linear")
    print("Table 18 | Linear 2026, hits, false hours, utility", score["H"], score["F"], score["U"])
    counts = {r["change"]: int(r["strict"]) for r in
              rows("experiments/findings/sensitivity.csv", task="R1")}
    grid = rows("experiments/unified/stability/out/summary.csv", cost=0)
    strict = {(r["group"], r["credit"], r["runs"]): int(r["strict"]) for r in grid}
    for k, v in (("cap5", "2"), ("runs4", "4"), ("runsfree", "free")):
        require(strict["3", "any", v] == counts[k], "R1 " + k)
    print("Table 19 | cap 1/5/10 percent, runs 4/free, notice 6/24 h, quiet 24 h, onset only")
    values = [counts[k] for k in ("cap1", "cap5", "cap10", "runs4", "runsfree", "notice6", "notice24")]
    values.extend((strict["24", "any", "2"], strict["3", "first", "2"]))
    require(values == [45, 28, 19, 8, 3, 28, 23, 55, 9], "R1 rule sensitivity")
    print(*values)
    print("Table 20 | pairs, separate, shared, omission, 7/27/54 days, all lengths")
    timing = rows("experiments/unified/time/out/summary.csv")
    separate = {(r["task"], r["metric"]): int(r["strict"])
                for r in timing if r["group"] == "separate"}
    full = [r for r in timing if r["group"] == "all"]
    require(len(full) == 7, "replay tasks")
    for r in full:
        key = (r["task"], r["metric"])
        print(*key, r["pairs"], separate.get(key, 0),
              *[r[k] for k in ("strict", "all_deletions", "pass7", "pass27", "pass54", "all_lengths")])


def provider_checks():
    data = "analysis/matched/results/"
    summary = rows(data + "rebuild_scores.csv")
    panels = rows(data + "rebuild_panels.csv")
    require(len(summary) == 3 and len(panels) == 4, "provider tasks")
    require(sum(int(r["downloaded"]) for r in summary) == 249, "provider files")
    require(sum(int(r["bundled"]) for r in summary) == 2, "bundled files")
    print("Table 21 | archived fit and CSV checks, no provider download")
    for r in summary:
        sub = [p for p in panels if p["task"] == r["task"]]
        ref = float(r["reference"])
        for mode in ("csv", "adapter"):
            require(abs(float(r[mode]) - ref) < 1e-9, mode)
            require(abs(sum(float(p[mode]) for p in sub) / len(sub) - ref) < 1e-9, mode)
        print(r["task"], r["downloaded"], r["bundled"], r["verified"], f"{ref:.6f}")


if __name__ == "__main__":
    model_checks()
    service_checks()
    provider_checks()
