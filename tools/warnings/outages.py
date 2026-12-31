"""Recreate calendar draws, restore one run and vary the retained bulletin."""

import csv
import hashlib
from pathlib import Path
import numpy as np
from replay import assign, profile, conflict
from services import STORM, FLARE, check, save

N = 10000


def breaks(t):
    return np.flatnonzero(np.diff(t) != 12) + 1


def generate(t, fit, rng, fixed=False):
    lengths = np.concatenate([runs for slots, runs in fit])
    if fixed:
        sizes = np.repeat(len(lengths), N)
        samples = None
    else:
        sizes = rng.poisson(len(lengths) * len(t) / sum(len(i) for i, _ in fit), N)
        samples = rng.choice(lengths, size=sizes.sum())
    valid = {
        h: np.array([i for i in range(len(t) - h + 1) if t[i + h - 1] - t[i] == 12 * (h - 1)])
        for h in set(lengths)
    }
    mask = np.zeros((N, len(t)), bool)
    at = 0
    for row, size in zip(mask, sizes):
        for r in rng.permutation(lengths) if fixed else samples[at : at + size]:
            starts = valid[r]
            for _ in range(1000):
                i = starts[rng.integers(len(starts))]
                if not row[max(i - 1, 0) : i + r + 1].any():
                    row[i : i + r] = True
                    break
            else:
                raise ValueError("No valid placement")
        at += size
    return mask


def calendars(r, out):
    with Path(__file__).with_name("gap_hashes.csv").open() as stream:
        hashes = {(int(z["year"]), z["fit"]): z["digest"] for z in csv.DictReader(stream)}
    fits = []
    for p, q in zip(r.windows, r.flares):
        slots = np.union1d(p.global_ids, q.global_ids)
        seq = r.hour[p.global_ids[p.missing]]
        fits.append((slots, [len(x) for x in np.split(seq, breaks(seq))]))
    rng = np.random.default_rng(20261219)
    seen = np.zeros(r.size, bool)
    masks = {m: np.zeros((N, r.size), bool) for m in ("pooled", "same", "cross", "fixed")}
    rows = []
    for k, p in enumerate(r.windows):
        ix = fits[k][0]
        # The earlier window owns the few overlapping file times.
        take = ~seen[ix]
        seen[ix] = True
        for mode, train in [
            ("pooled", fits),
            ("same", [fits[k]]),
            ("cross", [fits[1 - k]]),
            ("fixed", [fits[k]]),
        ]:
            if mode == "fixed":
                z = np.zeros((N, len(ix)), bool)
                z[:, np.searchsorted(ix, p.global_ids)] = generate(
                    r.hour[p.global_ids], train, np.random.default_rng(460000 + p.year), True
                )
            else:
                z = generate(r.hour[ix], train, rng)
            digest = hashlib.sha256(z.tobytes()).hexdigest()
            if mode != "fixed":
                check(digest, hashes[p.year, mode], "calendar digest")
            masks[mode][:, ix[take]] = z[:, take]
            rows.append(dict(window=p.year, design=mode, draws=N, slots=len(ix), sha256=digest))
    save(out, "calendars", rows)
    return masks


def ranking(h, f, design, year, select, group):
    a = h[:, :, [0, 2]] > 0
    diff = a.sum(1)[:, 0] - a.sum(1)[:, 1]
    loss = a[0] & ~a
    same = np.sign(diff) == np.sign(diff[0])
    saved = f[:, 0] - f[:, 2]
    lo, med, hi = np.quantile(saved[select], [0.05, 0.5, 0.95])
    return dict(
        design=design,
        window=year,
        subset=group,
        n=len(diff[select]),
        flips=(diff[select] * diff[0] < 0).sum(),
        ties=(diff[select] == 0).sum(),
        leader_same_events_changed=(same & (a != a[0]).any((1, 2)))[select].sum(),
        joint_miss=loss[select].all(2).any(1).sum(),
        bulletin_losses=loss[select, :, 0].sum(),
        history_losses=loss[select, :, 1].sum(),
        saving05=lo,
        saving50=med,
        saving95=hi,
    )


def restore(r, out, g, h, x):
    lost = (h[0] > 0) & (h == 0)
    flare = (x[0] > 0) & (x == 0)
    joint = lost.any(1)[:, :, None] & flare.any(1)[:, None, :]
    check(joint[1].any(), False, "joint loss under archive gaps")
    recovery = np.zeros_like(joint)
    pairs, detail = [], []
    for i in np.flatnonzero(joint.any((1, 2))):
        ids = np.flatnonzero(g[i])
        pairs.extend((i, run) for run in np.split(ids, breaks(r.hour[ids])))
    for j in range(0, len(pairs), 128):
        sel, runs = zip(*pairs[j : j + 128])
        ii = np.array(sel)
        v = g[ii].copy()
        for k, run in enumerate(runs):
            v[k, run] = False
        u, _, z, _ = r.score(v)
        got = (lost[ii] & (u > 0)).any(1)[:, :, None] & (flare[ii] & (z > 0)).any(1)[:, None, :]
        np.logical_or.at(recovery, ii, got)
        for k, m, n in zip(*np.where(got)):
            detail.append(
                dict(
                    draw=ii[k] - 1,
                    start=r.slots[runs[k][0]],
                    end=r.slots[runs[k][-1]],
                    storm=STORM[m],
                    flare=FLARE[n],
                )
            )
    rows = [
        dict(storm=s, flare=f, joint=joint[:, i, j].sum(), restored=recovery[:, i, j].sum())
        for i, s in enumerate(STORM)
        for j, f in enumerate(FLARE)
    ]
    save(out, "restoration", rows)
    save(out, "restored_runs", detail)
    check(
        [
            joint[:, 0, 1].sum(),
            recovery[:, 0, 1].sum(),
            joint[:, 0, 4].sum(),
            recovery[:, 0, 4].sum(),
        ],
        [478, 203, 408, 155],
        "same run",
    )
    check(
        sorted(
            {z["start"][:6] for z in detail if z["storm"] == "Bulletin" and z["flare"] == "Ridge"}
        ),
        ["202511"],
        "month of restored run",
    )


def options(r, out, g):
    # A conflict is impossible when no flare decision can depend on the triple.
    relevant = np.zeros(r.size, bool)
    for f in r.fl:
        relevant[f.ids[f.ids >= 0]] = True
    candidates = relevant[r.triples].any(1)
    count = sum(g[:, ids].astype("u1") for ids in r.triples.T)
    table = np.array(r.slots)[r.triples[:, 0]] == "202511070030"
    rows = []
    for lost in (2, 3):
        i, j = np.where((count == lost) & candidates)
        change, exact, nconf, draws = 0, 0, 0, set()
        for batch in range(0, len(i), 64):
            ii, jj = i[batch : batch + 64], j[batch : batch + 64]
            v = assign(g[ii], r.triples[jj])
            s, sf, f, ff = r.score(v)
            a, sh, sc = profile(s, sf)
            b, fh, fc = profile(f, ff)
            bad = conflict(a, b)
            anybad = bad.any((1, 2))
            nconf += int(anybad.sum())
            draws.update(ii[anybad])
            sw = table[jj] & ~bad[:, 0, 1] & bad[:, 0, 4]
            change += int(sw.sum())
            for z, delta in [
                (sh[:, :, 0], [0, 0, 0]),
                (sc[:, :, 0], [0, 0, 3]),
                (fh[:, :, 1], [0, 0, 0]),
                (fc[:, :, 1], [0, -1, -1]),
                (fh[:, :, 4], [0, 0, 1]),
                (fc[:, :, 4], [0, 0, 0]),
            ]:
                sw &= ((z - z[:, :1]) == delta).all(1)
            exact += int(sw.sum())
        rows.append(
            dict(
                missing=lost,
                windows=(count == lost).sum(),
                conflicts=nconf,
                draws_with_conflict=len(draws),
                nov7_windows=(count[:, table] == lost).sum(),
                nov7_switch=change,
                nov7_same_deltas=exact,
            )
        )
    save(out, "local_windows", rows)
    check(
        [list(k.values()) for k in rows],
        [[2, 139508, 1676, 1365, 122, 93, 67], [3, 120345, 1133, 570, 109, 33, 0]],
        "retained editions",
    )


def outages(out, r):
    print("Outages    drawing calendars and verifying six published hashes ...", flush=True)
    designs = calendars(r, out)
    baseline = np.stack([np.zeros(r.size, bool), r.archive])
    rows = []
    for name, masks in designs.items():
        g = np.vstack((baseline, masks))
        a, f = r.batch(g, False)
        row = ranking(a, f, name, "both", slice(2, None), "all")
        rows.append(row)
        print(
            " ",
            name,
            "same leader, different events:",
            row["leader_same_events_changed"],
            flush=True,
        )
    check(
        [z["leader_same_events_changed"] for z in rows],
        [3753, 4364, 2728, 4704],
        "changed events",
    )
    check(
        list(rows[0].values())[4:],
        [1, 15, 3753, 2220, 4433, 3960, 276, 294, 312],
        "outage ranking",
    )
    g = np.vstack((baseline, designs["pooled"]))
    del designs
    h, f, x, y = r.batch(g)
    check(h[1, :, [0, 2]], h[0, :, [0, 2]], "archive leads")
    cap = np.arange(len(g)) >= 2
    run_cap = cap.copy()
    trace = {}
    for p, model in zip(r.windows, r.storms):
        v = g[:, p.global_ids]
        starts = v.copy()
        starts[:, 1:] &= ~v[:, :-1] | (np.diff(r.hour[p.global_ids]) != 12)
        cap &= v.sum(1) <= len(p.slots) // 20
        run_cap &= starts.sum(1) <= 2
        trace[f"files{p.year}"] = v.sum(1)
        trace[f"runs{p.year}"] = starts.sum(1)
        hh, ff = [
            np.concatenate(z)
            for z in zip(*(model(g[k : k + 128]) for k in range(0, len(g), 128)))
        ]
        rows.append(ranking(hh, ff, "pooled", p.year, slice(2, None), "all"))
    for key, idx in [("archive", slice(1, 2)), ("file_cap", cap), ("both_caps", cap & run_cap)]:
        rows.append(ranking(h, f, "pooled", "both", idx, key))
    check(
        [[z["n"], z["flips"], z["ties"]] for z in rows[4:]],
        [[N, 0, 1], [N, 5, 581], [1, 0, 0], [8717, 0, 13], [25, 0, 0]],
        "window checks",
    )
    save(out, "outages", rows)
    # Report every changed warning identity and lead in the main simulation.
    changed = []
    for k, i, j in zip(*np.where(h[2:, :, [0, 2]] != h[0][:, [0, 2]])):
        m = 2 * j
        changed.append(
            dict(
                draw=k + 1,
                onset=r.onset[i],
                model=STORM[m],
                original_h=h[0, i, m],
                replay_h=h[k + 2, i, m],
            )
        )
    save(out, "warning_changes", changed)
    checks = []
    for i in [
        0,
        1,
        *list(2 + np.flatnonzero((h[2:, :, 2] > 0).sum(1) > (h[2:, :, 0] > 0).sum(1))),
    ]:
        for j, onset in enumerate(r.onset):
            checks.append(
                dict(
                    calendar=("intact" if i == 0 else "archive" if i == 1 else f"draw-{i - 1}"),
                    onset=onset,
                    bulletin_h=h[i, j, 0],
                    history_h=h[i, j, 2],
                )
            )
    save(out, "rank_reversal", checks)
    counts = (h > 0).sum(1)
    save(
        out,
        "draws",
        [
            dict(
                draw=k - 1,
                bulletin=counts[k, 0],
                history=counts[k, 2],
                hours_saved=f[k, 0] - f[k, 2],
                **{name: v[k] for name, v in trace.items()},
            )
            for k in range(2, len(g))
        ],
    )
    switch = np.vstack(
        [sum(m(g[i : i + 128], True) for m in r.switch) for i in range(0, len(g), 128)]
    )
    flips = (switch[2:, :, 0] * switch[2:, :, 1] < 0).sum(0)
    check(flips, [9811, 578, 307, 9252], "utility reversals")
    save(
        out,
        "switches",
        [
            dict(gap_h=gap, strong_weight=w, reversals=value, draws=N)
            for (gap, w), value in zip([(0, 1), (0, 2), (24, 1), (24, 2)], flips)
        ],
    )
    print("Outages    restoring shared gaps and evaluating overlapping windows ...", flush=True)
    restore(r, out, g, h, x)
    options(r, out, g[2:])
    print("Outages    1 reversal, 15 ties, 203 shared recoveries, 1,676 conflicts", flush=True)
