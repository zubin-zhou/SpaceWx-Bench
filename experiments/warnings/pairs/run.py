"""Reproduce the pairwise tables, including explicit witnesses."""

import sys, csv, json, hashlib, zipfile
from pathlib import Path
import itertools as it
from datetime import timedelta
from collections import defaultdict
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(HERE.parent / "checks/mask")]
from spacewx.paired.engine import Panel, issue, encode, negative, Problem, bounds, stamp, runs
from spacewx.paired.models import KP, RADIO, pack, fit
from spacewx.core import write
from paired import draws, interval, fmt, KP_SEED


def series(d, a, b, year):
    dates = [stamp(r[1]) for r in d.rows]
    start = stamp(str(year if not d.solar else 2024) + "-01-01T00:00:00Z")
    group = [(t - start).days // 28 for t in dates]
    assert min(group) >= 0
    n = max(group) + 1
    # D6 is one consecutive panel. Do not break shared targets across leads.
    observations = []
    for h in d.w:
        block = np.zeros((n, 2))
        for g, (_, t, lead, _, _, pred) in zip(group, d.rows):
            if lead == h:
                val = d.gap(pred[a][0], pred[b][0], d.obs[t])
                block[g] += (val, 1.0)
        observations.append(block)
    ans = {}
    for span in (28, 56):
        w = draws(int(year) if not d.solar else 2024, n, span, KP_SEED)
        data = np.array([w @ block for block in observations])
        ans[span] = (1 if d.solar else 1000) * np.mean(data[:, :, 0] / data[:, :, 1], axis=0)
    return ans


def clusters(year):
    truth = pack("verify")
    hours = sorted(
        {t for date, t, *_ in pack("header")["cases"] if date.startswith(year) and truth[t] >= 21}
    )
    groups = []
    for h in hours:
        if not groups or stamp(h) - stamp(groups[-1][-1]) > timedelta(hours=72):
            groups.append([])
        groups[-1].append(h)
    return groups


def calculate(out):
    out.mkdir(parents=True)
    registry = {}
    rosters = {}
    rows = []
    breaks = []
    bands = []
    samples = []
    episodes = []
    fits = []
    scores = []
    for period, clock in [
        *it.product(["2025", "2026"], ["header", "modified", "wmo"]),
        ("N24", "triples"),
    ]:
        solar = period == "N24"
        task = "D6" if solar else "KP"
        names, slots, cases = issue(task, period, clock)
        d = Panel(task, (names, slots, cases))
        print(period, clock, len(names), flush=True)
        models = RADIO if solar else KP
        baseline = "persistence" if solar else "cal"
        study = period + "-" + clock
        rosters[study] = [[k, slots[k]] for k in names]
        base = dict(period=period, clock=clock, reports=len(names))
        if not solar:
            for h in d.w:
                m, w, _ = fit(clock, h)
                fits.append(
                    dict(
                        **base,
                        lead=h,
                        training=m["joint"]["n"],
                        weight=w,
                        origins=d.counts[h],
                        covered=sum(bool(r[3]) for r in cases if r[2] == h),
                        pin=d.pin,
                    )
                )
        for model in models:
            for h in d.w:
                sel = [r for r in cases if r[2] == h]
                value = sum(
                    abs(r[5][model][0] - d.obs[r[1]]) ** (1 if solar else 2) for r in sel
                ) / len(sel)
                scores.append(
                    dict(
                        **base, model=model, lead=h, n=len(sel), loss=value * (1 if solar else 1000)
                    )
                )
        caps = [len(names) * r // 100 for r in (1, 5, 10)]
        grid = [(k, b) for k in caps for b in (1, 2, "free")]
        full = {}
        for m in models:
            z = d.problem(m, baseline)[0]
            full[m] = bounds(z, caps)

        def witness(panel, a, b, ans, budget, limit, cuts=()):
            value, lost = ans
            assert len(lost) <= budget and (limit == "free" or runs(lost, cuts) <= limit)
            panel.replay(a, b, lost, value)
            key = hashlib.sha256(encode([study, lost])).hexdigest()[:20]
            assert registry.setdefault(key, [study, lost]) == [study, lost]
            return key

        def analyze(panel, a, b, mode="primary", cuts=()):
            p, parts = panel.problem(a, b)
            den = panel.den
            main = mode == "primary"
            meta = dict(**base, first=a, second=b, mode=mode)
            test = grid if main else [(caps[1], i) for i in (2, "free") if i != "free" or not cuts]
            sizes = list(range(caps[-1] + 1)) if main else [caps[1]]
            lo = bounds(p, sizes, cuts=cuts)
            hi = bounds(negative(p), sizes, cuts=cuts)
            if main:
                single = Problem(names, p.gain, {t: z for t, z in p.terms.items() if len(t) == 1})
                add = bounds(single, caps)
                leads = [bounds(z, caps) for z in parts]
                for limit in (1, 2, "free"):
                    series_ = lo if p.gain > 0 else hi
                    values = [series_[k, limit][0] for k in sizes]
                    assert all(l >= r for l, r in zip(values, values[1:]))
                    record = dict(
                        **meta,
                        nominal=p.gain / den,
                        leader=a if p.gain > 0 else b if p.gain < 0 else "tie",
                        segments=limit,
                        through=caps[-1],
                    )
                    for label, fun in [
                        ("nonpositive", lambda x: x <= 0),
                        ("negative", lambda x: x < 0),
                    ]:
                        k = next((k for k, v in enumerate(values) if fun(v)), None)
                        record[label] = "" if k is None else k
                        record[label + "_id"] = (
                            ""
                            if k is None
                            else witness(
                                panel,
                                a,
                                b,
                                (
                                    series_[k, limit][0] * (1 if p.gain > 0 else -1),
                                    series_[k, limit][1],
                                ),
                                k,
                                limit,
                            )
                        )
                    breaks.append(record)
            for k, l in test:
                low, m1 = lo[k, l]
                high, m2 = hi[k, l]
                high = -high
                assert low <= p.gain <= high
                row = dict(
                    **meta,
                    cap=k,
                    segments=l,
                    nominal=p.gain / den,
                    minimum=low / den,
                    maximum=high / den,
                    den=den,
                    min_units=low,
                    max_units=high,
                    min_id=witness(panel, a, b, (low, m1), k, l, cuts),
                    max_id=witness(panel, a, b, (high, m2), k, l, cuts),
                    min_removed=len(m1),
                    min_runs=runs(m1, cuts),
                    max_removed=len(m2),
                    max_runs=runs(m2, cuts),
                )
                for name in (
                    "separate",
                    "isolated",
                    "isolated_replayed",
                    "first_floor",
                    "second_floor",
                    "floor_difference",
                    "first_id",
                    "second_id",
                ):
                    row[name] = ""
                if main:
                    sep = sum(r[k, l][0] for r in leads)
                    assert sep <= low
                    aa, bb = [full[m][k, l] for m in (a, b)]
                    row.update(
                        separate=sep / den,
                        isolated=add[k, l][0] / den,
                        isolated_replayed=p.value(add[k, l][1]) / den,
                        first_floor=aa[0] / den,
                        second_floor=bb[0] / den,
                        floor_difference=(aa[0] - bb[0]) / den,
                        first_id=witness(panel, a, baseline, aa, k, l),
                        second_id=witness(panel, b, baseline, bb, k, l),
                    )
                rows.append(row)
            return lo

        for a, b in it.combinations(models, 2):
            analyze(d, a, b)
            primary = (a, b) in [("joint", "tuned"), ("joint", "boost"), ("trend", "midpoint")]
            if primary and clock in ("header", "triples"):
                bands.append(dict(**base, first=a, second=b))
                samples.append(series(d, a, b, period))
            if solar:
                analyze(Panel(task, (names, slots, cases), recover=True), a, b, "recover")
            else:
                analyze(d, a, b, "clock_gap", d.cuts)
                if set((a, b)) & {"tuned", "half"}:
                    analyze(
                        Panel(task, issue(task, period, clock, native=True)), a, b, "native_mix"
                    )
        if clock == "header":
            for group in clusters(period):
                start = stamp(group[0]) - timedelta(hours=48)
                end = stamp(group[-1]) + timedelta(hours=48)
                sub = Panel(
                    task, (names, slots, [r for r in cases if not start <= stamp(r[1]) <= end])
                )
                for b in ("tuned", "boost"):
                    z = analyze(sub, "joint", b, "omit_" + group[0])
                    episodes.append(
                        dict(
                            period=period,
                            first=group[0],
                            last=group[-1],
                            bins=len(group),
                            removed24=d.counts[24] - sub.counts[24],
                            removed48=d.counts[48] - sub.counts[48],
                            second=b,
                            two=z[caps[1], 2][0] / sub.den,
                            free=z[caps[1], "free"][0] / sub.den,
                        )
                    )
    for span in (28, 56):
        lim, report = interval([s[span] for s in samples], "nominal", span)
        for r, s, (a, b) in zip(bands, samples, lim):
            r.update(
                nominal=s[span][0],
                **{
                    "lo" + str(span): a,
                    "hi" + str(span): b,
                    "critical" + str(span): report["critical"],
                },
            )
    for name, data in [
        ("ranges", rows),
        ("crossing", breaks),
        ("strong", episodes),
        ("nominal", bands),
        ("fits", fits),
        ("scores", scores),
    ]:
        write(out / (name + ".csv"), data)
    with zipfile.ZipFile(out / "masks.zip", "x") as z:
        z.writestr(
            zipfile.ZipInfo("masks.json", (2026, 12, 13, 0, 0, 0)),
            encode(dict(rosters=rosters, masks=registry)),
            compress_type=8,
            compresslevel=9,
        )
    print(len(rows), len(registry))


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("Enable assertions")
    calculate(Path(sys.argv[1]))
