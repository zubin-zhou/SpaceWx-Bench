"""Secondary checks on directional splitting and the coarseness of the weight grid."""

from bisect import insort
from collections import Counter
from datetime import date
from fractions import Fraction
from pathlib import Path

from archive import (
    HERE,
    HOURS,
    SCALE,
    Archive,
    dates,
    decimal,
    digest,
    need,
    read,
    save,
    write,
)
from decisions import annual_truth, boundary, check_lock
from menus import actions, reports

SECOND = "1b1f2f50a23b3a4b0735ec69aebe066054554dff8842e3584ad55d749fbcfc3a"
HALF = Fraction(1, 2)
EXTRA = (
    ("D", "F"),
    ("D", "X"),
    ("U", "T"),
    ("D", "U"),
    ("D", "T"),
    ("Dr", "Cr"),
    ("Dr", "D"),
    ("Cr", "C"),
    ("Bmr", "Amr"),
    ("Dr", "half"),
    ("Dr", "trend"),
    ("Dr", "G_plus"),
)


class Blend:
    """A weighted absolute loss in w, omitting terms constant in w."""

    def __init__(self):
        self.mass = Counter()
        self.values = []
        self.total = 0
        self.loss = [0] * 5
        self.n = 0
        self.latest = ""

    def add(self, stamp, y, x, step):
        self.n += 1
        self.latest = max(self.latest, stamp)
        if step:
            r = Fraction(y - x, step)
            if not self.mass[r]:
                insort(self.values, r)
            self.mass[r] += abs(step)
            self.total += abs(step)
            for q in range(5):
                self.loss[q] += abs(4 * (y - x) - q * step)

    def estimate(self, real):
        if not real:
            return Fraction(min((2, 1, 3, 0, 4), key=self.loss.__getitem__), 4)
        if not self.total:
            return HALF
        cumulative = 0
        for i, r in enumerate(self.values):
            cumulative += self.mass[r] * 2
            if cumulative >= self.total:
                right = self.values[i + 1] if cumulative == self.total else r
                point = max(r, min(right, HALF))
                return min(Fraction(1), max(Fraction(0), point))
        raise ValueError("Invalid median")


def split(a):
    f, lag = a.f - a.x, a.change
    return (int(f > 0) - int(f < 0), int(lag > 0) - int(lag < 0), a.state)


def horizon(acts, data, labels, h):
    plain, trend = Blend(), Blend()
    groups = {(k, d): Blend() for k in ("F", "X", "U", "Dr") for d in (-1, 1)}
    queue = sorted((r.release, d) for d, r in data.items() if (d, h) in acts)
    year = cursor = 0
    for t in dates():
        a = acts[t, h]
        if year != t.year:
            year = t.year
            am, bm = Blend(), Blend()
            for day, (at, value) in labels[year].items():
                v = acts[day, h]
                if not v.current or day not in data:
                    continue
                both = max(at, data[day].release)
                if both < boundary(year):
                    need(v.clock < str(day) + "T20:00:00Z" < both, "Annual label")
                    am.add(both, value, v.x, v.f - v.x)
                    bm.add(both, data[day].level, v.x, v.f - v.x)
        while cursor < len(queue) and queue[cursor][0] < a.clock:
            release, d = queue[cursor]
            cursor += 1
            v = acts[d, h]
            if not v.current:
                continue
            need(v.clock < str(d) + "T20:00:00Z" < release, "Report feedback")
            flux, step = data[d].level, v.f - v.x
            plain.add(release, flux, v.x, step)
            trend.add(release, flux, v.x, v.change)
            fs, xs, ds = split(v)
            for k, s in (("F", fs), ("X", xs), ("U", ds), ("Dr", ds)):
                if s:
                    groups[k, s].add(release, flux, v.x, v.change if k == "U" else step)

        def state(k, s):
            if s and groups[k, s].n:
                return groups[k, s]
            return trend if k == "U" else plain

        f, x, b = split(a)
        record = dict(target=str(t), lead=h, clock=a.clock, pair=int(bool(a.current)))
        calculators = dict(
            F=state("F", f),
            X=state("X", x),
            T=trend,
            U=state("U", b),
            Cr=plain,
            Dr=state("Dr", b),
            Amr=am,
            Bmr=bm,
        )
        for k, fn in calculators.items():
            need(
                fn.latest < (boundary(year) if k in ("Amr", "Bmr") else a.clock), "Training release"
            )
            weight = fn.estimate(k.endswith("r"))
            shift = a.change if k in ("T", "U") else a.f - a.x
            record[k + "_count"] = fn.n
            record[k + "_last"] = fn.latest
            record[k + "_w"] = str(weight)
            record[k] = str(a.x + weight * shift)
        yield record


def freeze(source, first, out):
    previous = check_lock(first)
    need(digest(HERE / "sensitivity.md") == SECOND, "Secondary design")
    out.mkdir(parents=True)
    data = reports(source)
    acts = actions(data)
    prior = {y: annual_truth(source, boundary(y)) for y in (2024, 2025, 2026)}
    file = out / "controls.csv"
    write(file, (r for h in HOURS for r in horizon(acts, data, prior, h)))
    seal = dict(design=SECOND, decisions=previous["decisions"], controls=digest(file))
    save(out / "controls.json", seal)
    return seal


def grade(paths, index, truth, panel, folder, out):
    import json

    from compare import CONTRASTS, YEARS, bands, tag

    lock = json.loads((folder / "controls.json").read_bytes())
    file = folder / "controls.csv"
    need(lock["controls"] == digest(file) and lock["design"] == SECOND, "Controls changed")
    extra = {}
    for row in read(file):
        key = date.fromisoformat(row["target"]), int(row["lead"])
        need(key in paths and key not in extra and index[key]["decision"] == row["clock"], "Key")
        extra[key] = {
            k: Fraction(row[k]) * SCALE for k in ("F", "X", "T", "U", "Cr", "Dr", "Amr", "Bmr")
        }
    need(set(extra) == set(paths), "Rosters")
    sequential = [dict(row) for row in panel]
    gaps, scores, parts = [], [], []
    for h in HOURS:
        loss = {}
        for t, row in zip(dates(), sequential, strict=True):
            methods = paths[t, h] | extra[t, h]
            loss[t] = {k: abs(p - truth[t][1] * SCALE) for k, p in methods.items()}
            for a, b in EXTRA:
                # Keep exact rational predictions. Integerize only each loss difference for resampling.
                row[tag(h, a, b)] = round(loss[t][a] - loss[t][b])
        for year in YEARS:
            days = [t for t in dates() if year == "all" or str(t.year) == year]
            for method in extra[days[0], h]:
                scores.append(
                    dict(
                        lead=h,
                        period=year,
                        model=method,
                        n=len(days),
                        mae=f"{float(sum(loss[t][method] for t in days) / len(days) / SCALE):.10f}",
                    )
                )
            for a, b in EXTRA:
                gap = [loss[t][a] - loss[t][b] for t in days]
                gaps.append(
                    dict(
                        lead=h,
                        period=year,
                        contrast=tag(h, a, b),
                        n=len(days),
                        difference=f"{float(sum(gap) / len(days) / SCALE):.10f}",
                        changed=sum(v != 0 for v in gap),
                    )
                )
            for state in ("1", "-1", "0"):
                items = [t for t in days if index[t, h]["state"] == state]
                delta = sum(loss[t]["D"] - loss[t]["C"] for t in items)
                parts.append(
                    dict(
                        lead=h,
                        period=year,
                        state=state,
                        calendar=len(days),
                        n=len(items),
                        pairs=sum(int(index[t, h]["pair"]) for t in items),
                        contribution=decimal(delta, len(days) * SCALE),
                    )
                )
    write(out / "control_scores.csv", scores)
    write(out / "control_differences.csv", gaps)
    write(out / "split.csv", parts)
    write(out / "expanded_gaps.csv", sequential)
    extra_pairs = [(h, a, b) for h in HOURS for a, b in EXTRA]
    return bands(sequential, out, CONTRASTS + extra_pairs, "expanded.csv")


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "first", "out"):
        cli.add_argument(name, type=Path)
    cfg = cli.parse_args()
    print(freeze(Archive(cfg.archive), cfg.first, cfg.out))
