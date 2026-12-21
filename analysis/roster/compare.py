"""Replay both rosters from paired block losses. See README for membership."""
import argparse
import csv
from itertools import combinations
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DRAWS = 20000


def read(f):
    with f.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def scores(task, span):
    cells = [r for r in read(HERE / f"{task}.csv") if int(r["span"]) == span]
    fields = list(cells[0])[4:]
    rng = np.random.default_rng(20261219 + int(task[1]) * 100 + span)
    parts = []
    for panel in sorted({r["panel"] for r in cells}):
        group = [r for r in cells if r["panel"] == panel]
        n = np.array([int(r["n"]) for r in group])
        sums = np.array([[float(r[k]) for k in fields] for r in group])
        if task == "D3":
            sums /= n[:, None]
            n = np.ones(len(group))
        years = np.array([r["stratum"] for r in group])
        weights = np.ones((DRAWS + 1, len(n)))
        for year in np.unique(years):
            idx = np.flatnonzero(years == year)
            weights[1:, idx] = rng.multinomial(len(idx), np.full(len(idx), 1 / len(idx)), size=DRAWS)
        means = (weights @ sums) / (weights @ n)[:, None]
        parts.append(np.sqrt(means) if task in ("D1", "D2", "D3") else means)
    by_seed = np.mean(parts, axis=0)
    names = [k.split("@")[0] for k in fields]
    return {m: by_seed[:, np.array(names) == m].mean(axis=1) for m in dict.fromkeys(names)}


def contrast(diff, leader):
    gap = diff[0]
    err = diff[1:] - diff[1:].mean()
    lo, hi = np.quantile(err, [0.025, 0.975])
    p = min(1., 2 * (1 + min((err <= gap).sum(), (err >= gap).sum())) / (DRAWS + 1))
    stats = dict(gap=gap, lower=gap-hi, upper=gap-lo, p=p)
    if leader:
        z = np.sort(err)
        shifts = np.nextafter(hi-z[::-1], np.inf)
        shifts = shifts[shifts >= 0]
        reject = np.searchsorted(z, lo-shifts) + DRAWS - np.searchsorted(z, hi-shifts, side="right")
        mde = shifts[np.flatnonzero(reject >= DRAWS * .80)[0]]
        stats.update(mde=mde, ratio=gap/mde)
    return stats


def run(folder):
    ranks, pairs, summary = [], [], []
    fixed_counts = []
    for ref in read(HERE.parent / "primary/results/primary.csv"):
        t = ref["task"]
        fixed = [k for k in list(ref)[8:] if ref[k]]
        for days in ([0] if t == "D3" else [28, 14, 56]):
            sc = scores(t, days)
            for key in fixed:
                np.testing.assert_allclose(sc[key][0], float(ref[key]), atol=1e-7, rtol=0)
            for label, members in [("fixed", fixed), ("expanded", list(sc))]:
                order = sorted(members, key=lambda m: sc[m][0])
                head = dict(task=t, roster=label, days=days)
                if days in (0, 28):
                    for i, m in enumerate(order, 1):
                        ranks.append(dict(**head, rank=i, model=m, score=sc[m][0], added=int(m not in fixed)))
                group = []
                for a, b in combinations(order, 2):
                    group.append(dict(**head, first=a, second=b, **contrast(sc[b]-sc[a], not group)))
                prev = 0.
                for j, row in enumerate(sorted(group, key=lambda x: x["p"])):
                    prev = min(1., max(prev, row["p"]*(len(group)-j)))
                    row["holm"] = prev
                nt = sum(x["holm"] < .05 for x in group)
                if days in (0, 28) and label == "fixed":
                    fixed_counts.append(nt)
                summary.append(dict(**group[0], entries=len(order), resolved=nt, pairs=len(group)))
                pairs.extend(group)
                if days in (0, 28):
                    s = summary[-1]
                    print(t, label, *order[:2], f"{nt}/{len(group)}", *(f"{s[k]:.7g}" for k in ("gap","mde","ratio","holm")))
    assert fixed_counts == [38, 115, 30, 12, 3, 64, 2], fixed_counts
    if folder:
        folder.mkdir(parents=True, exist_ok=False)
        for name, data in [("scores", ranks), ("pairs", pairs), ("summary", summary)]:
            with (folder / f"{name}.csv").open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(data[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="new directory for scores, all pairs and summaries")
    run(parser.parse_args().out)
