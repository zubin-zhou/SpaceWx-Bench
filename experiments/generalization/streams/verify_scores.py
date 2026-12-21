"""Check every cell in the paired-feed result tables using alternate computations."""

import argparse
import csv
import itertools
import json
import math
from pathlib import Path
import numpy as np
from verify_data import SIZE, ensure
from verify_forecasts import read, grid, route, when, BASE, SEGMENTS, SOURCES, LEADS, BACKUPS

SCHEMA = {
    "eligibility": 3,
    "overlap": 5,
    "labels": 2,
    "leads": 4,
    "services": 5,
    "contrasts": 6,
    "deletions": 7,
    "paths": 6,
    "gaps": 3,
    "offsets": 5,
    "final": 3,
}


class Reader:
    def __init__(self, root):
        self.tables = {}
        self.counts = {}
        self.fields = 0
        self.max_error = 0.0
        for name, n in SCHEMA.items():
            with (root / (name + ".csv")).open(encoding="utf-8", newline="") as f:
                content = csv.reader(f, strict=True)
                head = next(content)
                ensure(len(head) == len(set(head)), "Duplicate field")
                records = {}
                for row in content:
                    key = tuple(row[:n])
                    ensure(key not in records and len(row) == len(head), "Table shape")
                    records[key] = dict(zip(head[n:], row[n:]))
                self.counts[name] = len(records)
                self.tables[name] = records

    def compare(self, name, idx, **fields):
        given = self.tables[name].pop(tuple(map(str, idx)))
        ensure(set(fields) == set(given), ("Fields", name, set(fields) ^ set(given)))
        for k, x in fields.items():
            s = given[k]
            if x is None:
                ok = s == ""
            elif isinstance(x, (np.floating, float)):
                ok = math.isclose(float(s), x, abs_tol=1e-8, rel_tol=0)
                self.max_error = max(self.max_error, abs(float(s) - x))
            else:
                ok = s == str(x)
            ensure(ok, (name, idx, k, x, s))
        self.fields += len(idx) + len(fields)


def seen(keys, ok):
    # Convolve the missing indicator. Row 0 covers [0,24) for an issue at hour 25.
    failures = np.convolve(1 - ok.astype(int), np.ones(24, int), mode="valid")
    ensure(np.min(keys) >= 25, "First complete history")
    return failures[keys - 25] == 0


def flags(v, k, t):
    code = np.zeros_like(t)
    for h in reversed(LEADS):
        if h >= k:
            code[seen(t + k - h, v)] = h
    return code


def intersect(z, left, right):
    x = set(np.flatnonzero(left))
    y = set(np.flatnonzero(right))
    n = len(x | y)
    return dict(
        n=z,
        a=len(x),
        b=len(y),
        both=len(x & y),
        only_a=len(x - y),
        only_b=len(y - x),
        neither=z - n,
        either=n,
        jaccard=len(x & y) / n if n else None,
    )


def geometry(readback, raw):
    for p, size in SIZE.items():
        ok = {f: np.isfinite(raw[p][f]).all(axis=1) for f in BASE}
        for h in LEADS:
            t = grid(p, h)
            masks = {f: seen(t, x) for f, x in ok.items()}
            for f, x in masks.items():
                readback.compare(
                    "eligibility",
                    [p, h, f],
                    hours=size,
                    usable=ok[f].sum(),
                    issues=len(t),
                    complete=x.sum(),
                    measured=len(t),
                    joint=x.sum(),
                    fitted=int(f != "M60"),
                    both_M45_O=(masks["M45"] & masks["O"]).sum(),
                )
        if p == "train_a":
            continue
        for s, x in ok.items():
            for key, ix in [("aligned", grid(p, 72) + 48), ("full", grid(p, 24))]:
                holes = ~x[ix.min() - 25 : ix.max() - 1]
                lengths = [len(list(group)) for state, group in itertools.groupby(holes) if state]
                missed = np.lib.stride_tricks.sliding_window_view(~x, 24)[ix - 25].sum(axis=1)
                n = (missed > 0).sum()
                readback.compare(
                    "gaps",
                    [p, s, key],
                    hours=size,
                    missing=(~x).sum(),
                    affect=sum(lengths),
                    runs=len(lengths),
                    singleton=lengths.count(1),
                    longest=max(lengths, default=0),
                    decisions=len(ix),
                    lost=n,
                    separate=missed.sum(),
                    overlap=missed.sum() - n,
                    complete=len(ix) - n,
                )
            if s == "O":
                continue
            readback.compare(
                "overlap",
                [p, s, "O", 0, "hour"],
                different_older=None,
                **intersect(size, x, ok["O"]),
            )
            for h in LEADS:
                t = grid(p, 72) + 72 - h
                left, right = (flags(available, h, t) for available in [x, ok["O"]])
                for kind, pick in {
                    "issued": lambda v: v == h,
                    "missed": lambda v: v != h,
                    "recoverable": lambda v: v > h,
                    "no_direct_or_earlier": lambda v: v == 0,
                }.items():
                    xx, yy = pick(left), pick(right)
                    change = (xx & yy & (left != right)).sum() if kind == "recoverable" else None
                    readback.compare(
                        "overlap",
                        [p, s, "O", h, kind],
                        different_older=change,
                        **intersect(len(t), xx, yy),
                    )
            for phase in range(3):
                times = np.arange(phase, size, 3)
                t = times[(times - 48 - 3 - 25 >= 0) & (times + 25 < size)]
                b = flags(ok["O"], 24, t)
                for offset in range(4):
                    a = flags(x, 24, t - offset)
                    for attr, yes in [
                        ("missed", lambda f: f != 24),
                        ("recoverable", lambda f: f > 24),
                    ]:
                        v = intersect(len(t), yes(a), yes(b))
                        readback.compare(
                            "offsets",
                            [p, s, phase, offset, attr],
                            decisions=len(t),
                            rtsw=v["a"],
                            omni=v["b"],
                            both=v["both"],
                            either=v["either"],
                            jaccard=v["jaccard"],
                        )


def label_detail(book, data):
    p = "test_c"
    dates = [when(p, k)[:10] for k in range(SIZE[p])]
    days = set(
        ["2020-08-%02d" % u for u in range(1, 21)] + ["2020-09-%02d" % u for u in range(9, 24)]
    )
    for part, idx in [("aligned", grid(p, 72) + 72), ("hourly", np.arange(len(dates)))]:
        groups = {
            "all": idx,
            "other": [k for k in idx if dates[k] not in days],
            "station_gap": [k for k in idx if dates[k] in days],
        }
        for k in idx:
            groups.setdefault(dates[k][:7], []).append(k)
        for source in ("MagNet", "OMNI2"):
            for name, ix in groups.items():
                diff = data[p][source][ix] - data[p]["Final"][ix]
                book.compare(
                    "final",
                    [part, name, source],
                    scheduled=len(ix),
                    compared=len(ix),
                    equal=(diff == 0).sum(),
                    different=(diff != 0).sum(),
                    absolute_sum=int(sum(abs(diff))),
                    signed_sum=int(sum(diff)),
                    max_abs=int(max(abs(diff))),
                )


def rmse(y, pred):
    return np.linalg.norm(y - pred) / math.sqrt(len(y)) if len(y) else None


def intervals(change, block_effect):
    active = int(np.sum(abs(block_effect) > 1.0e-10))
    sample = change[1:10001]
    n = np.isfinite(sample).sum()
    if active >= 3 and n >= 9500:
        lo, hi = np.nanpercentile(sample, [2.5, 97.5])
    else:
        lo = hi = None
    return dict(
        gap=change[0],
        low=lo,
        high=hi,
        active=active,
        replicates=n,
        min_delete=np.nanmin(change[10001:]),
        max_delete=np.nanmax(change[10001:]),
    )


def moments(p, blocks):
    m = math.ceil(SIZE[p] / 648)
    rng = np.random.Generator(np.random.PCG64(41235))
    draws = rng.choice(m, size=(10000, m), replace=True)
    start = np.flatnonzero(np.r_[True, np.diff(blocks) != 0])
    ensure(np.array_equal(blocks[start], np.arange(m)), "Empty block")

    def all_sums(vec):
        b = np.add.reduceat(vec, start)
        return np.r_[b.sum(), b[draws].sum(axis=1), b.sum() - b], b

    n, lens = all_sums(np.ones(len(blocks)))
    ensure(n.min() > 0, "Empty resample")

    def calc(a, b, y):
        # Compute differences by factoring the squared loss change.
        left = a - y
        right = b - y
        first, _ = all_sums(left**2)
        last, _ = all_sums(right**2)
        differences = (b - a) * (a + b - 2 * y)
        total, parts = all_sums(differences)
        den = np.sqrt(first / n) + np.sqrt(last / n)
        return total / (n * den), differences / den[0], parts / den[0]

    return lens, calc


def evaluate(book, data, forecasts):
    for p in SEGMENTS:
        for h in LEADS:
            now = grid(p, h)
            idx = grid(p, 72) + 72
            av = data[p]["MagNet"][idx] - data[p]["OMNI2"][idx]
            count = len(idx)
            book.compare(
                "labels",
                [p, h],
                n=count,
                magnet=count,
                omni=count,
                paired=count,
                different=(av != 0).sum(),
                max_abs=max(abs(av)),
                mean_abs=np.mean(abs(av)),
            )
            blocks = (idx - h) // 648
            lengths, func = moments(p, blocks)
            f = forecasts[p, h]
            for label in ["MagNet", "OMNI2"]:
                full = data[p][label]
                y = full[now + h]
                target = full[idx]
                vals = {}
                for s in SOURCES:
                    gate = f[s + "_emit"].astype(bool)
                    x = f[s + "_native"]
                    book.compare(
                        "leads",
                        [p, h, label, s],
                        n=len(now),
                        measured=len(y),
                        strict=gate.sum(),
                        joint=gate.sum(),
                        strict_rmse=rmse(y[gate], x[gate]),
                        native=rmse(y, x),
                        inclusive=rmse(y, f[s + "_inclusive"]),
                        mean=rmse(y, f["mean"]),
                    )
                    for mode, lead, before, after in route(p, h, s, forecasts):
                        d, terms, bg = func(before, after, target)
                        vals[s, mode] = (lead > h, d, terms, bg)
                        book.compare(
                            "services",
                            [p, h, label, s, mode],
                            n=count,
                            measured=count,
                            strict=(lead == h).sum(),
                            older=(lead > h).sum(),
                            used_48=((lead > h) & (lead == 48)).sum(),
                            used_72=((lead > h) & (lead == 72)).sum(),
                            backup_both=(lead == 0).sum(),
                            older_measured=(lead > h).sum(),
                            changed=(before != after).sum(),
                            direct_fallback=rmse(target, before),
                            reuse=rmse(target, after),
                            **intervals(d, bg),
                        )
                for mode in BACKUPS:
                    for a, b in [("M1", "O"), ("M45", "O"), ("PM", "PO")]:
                        key = [p, h, label, mode, a, b]
                        left, ad, at, ab = vals[a, mode]
                        right, bd, bt, bb = vals[b, mode]
                        common = left & right
                        book.compare(
                            "contrasts",
                            key,
                            change_a=ad[0],
                            change_b=bd[0],
                            only_a=at[left & ~right].sum() / count,
                            only_b=-bt[~left & right].sum() / count,
                            both=(at[common].sum() - bt[common].sum()) / count,
                            **intervals(ad - bd, ab - bb),
                        )
                        for j, n in enumerate(lengths):
                            book.compare(
                                "deletions",
                                key + [j],
                                start=when(p, j * 648),
                                end=when(p, min((j + 1) * 648, SIZE[p])),
                                clock_check=int(p == "test_a" and j == 32),
                                removed=int(n),
                                change_a=ad[10001 + j],
                                change_b=bd[10001 + j],
                                gap=ad[10001 + j] - bd[10001 + j],
                            )
                    for name, joint, mid in [
                        ("values_first", "MO", ["values", "fit"]),
                        ("fit_first", "OM", ["fit", "values"]),
                    ]:
                        path = ["M45", "MM", joint, "OO", "O"]
                        for k, word in enumerate(["mask_M45", *mid, "mask_O"]):
                            a, b = path[k : k + 2]
                            _, x, _, bx = vals[a, mode]
                            _, z, _, bz = vals[b, mode]
                            book.compare(
                                "paths",
                                [p, h, label, mode, name, k + 1],
                                before=a,
                                after=b,
                                term=word,
                                **intervals(x - z, bx - bz),
                            )
        print("Recomputed", p, flush=True)


def run(work, models, tables, out):
    data, _, forecasts = read(work, models)
    book = Reader(tables)
    geometry(book, data)
    label_detail(book, data)
    evaluate(book, data, forecasts)
    ensure(not any(book.tables.values()) and sum(book.counts.values()) == 6758, "Table coverage")
    report = dict(
        status="passed", tables=book.counts, fields=book.fields, max_abs=float(book.max_error)
    )
    with out.open("xb") as f:
        f.write((json.dumps(report, indent=2) + "\n").encode())
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("inputs", "models", "tables", "out"):
        p.add_argument("--" + k, type=Path, required=True)
    args = p.parse_args()
    print(run(args.inputs, args.models, args.tables, args.out))
