"""Recalculate matched and unconditional risk, outage controls and entrant scores."""

import csv, sys, argparse, json, datetime as dt
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "refresh"))
from windows import NAMES, GROUPS, check, read, sha
from inference import generate, family, scales, dump
from report import statistics

DRAWS = 10000


def rows(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def ci(v, draws):
    # Max of absolute studentized deviations over the declared family.
    _, _, lo, hi = family(np.concatenate([v[None], draws]))
    return lo, hi


def model(data, out):
    _, panel = statistics(HERE.parent / "refresh/data/panel")
    n = panel["n"][47:51]
    base = panel["squares"][47:51, :, :3, NAMES.index("h48_24W")]
    labels = ["tree", "linear", "attention", "11", "37", "71", "mean"]
    box = np.zeros((4, 14, 7, 4))
    box[:, :, :3] = base
    seen = set()
    for r in rows(data / "patch.csv"):
        i, j, k = int(r["year"]) - 2022, int(r["block"]), labels.index(r["model"])
        check(
            0 <= i < 4
            and 0 <= j < 14
            and 3 <= k < 7
            and n[i, j] == int(r["n"])
            and (i, j, k) not in seen,
            "Patch keys",
        )
        seen.add((i, j, k))
        box[i, j, k] = [float(r[t]) for t in GROUPS]
    check(len(seen) == 224, "Missing patch rows")
    scores = []
    for i in range(5):
        y = 2022 + i if i < 4 else "pooled"
        z = box[i] if i < 4 else box
        m = n[i].sum() if i < 4 else n.sum()
        s = scales(z.reshape(-1, 7, 4).sum(0) / m)
        for key, val in zip(labels, s):
            scores.append(dict(year=y, model=key, n=m, **dict(zip(GROUPS, val))))
        if i == 4:
            continue
        folder = data / f"fit{y}"
        seal = read(folder / "sealed.json")
        checks = read(folder / "scores/report.json")
        check(
            checks["submission"] == seal["mean"]
            and checks["rows"] == m
            and checks["scores"] == sha(folder / "scores/scores.csv"),
            "Entrant receipts",
        )
        for r in rows(folder / "scores/scores.csv"):
            q = GROUPS.index(r["task"])
            check(
                abs(s[6, q] - float(r["score"])) < 1e-8
                and abs(s[labels.index(r["comparator"]), q] - float(r["baseline"]))
                < 1e-8,
                "Official entrant",
            )
    dump(out, "scores", scores)
    # Secondary diagnostic after seeing the patch head's order violations.
    diag = HERE.parent / "refresh/data/diagnostics/diagnostics.npz"
    check(
        sha(diag) == "e36a41b4c1a1cdcd0fd24aa181f509d7b63b1cba27c484e8c3392249aeb18aac",
        "Order summary",
    )
    raw = read(data / "raw-audit.json")
    with np.load(diag, allow_pickle=False) as f:
        original = f["order"][47:51, :3, NAMES.index("h48_24W")]
    adj = np.array(
        [
            [raw["projection"][str(y)][m][1:] for m in labels[3:]]
            for y in range(2022, 2026)
        ]
    )
    moves = np.concatenate([original, adj], axis=1)
    check((moves[:, :, 1:].sum(2) <= 1e-10).all(), "Nested sum")
    records = []
    for i in range(5):
        year = i + 2022 if i < 4 else "pooled"
        for j, label in enumerate(labels):
            row = scores[7 * i + j]
            bad, delta_e, delta_o = moves[i, j] if i < 4 else moves[:, j].sum(0)
            size = row["n"]
            if i < 4 and label == "mean":
                check(
                    bad
                    == read(data / f"fit{year}/scores/report.json")[
                        "nesting_violations"
                    ],
                    "Order count",
                )
            records.append(
                dict(
                    year=year,
                    model=label,
                    n=size,
                    violations=int(bad),
                    entry_change=delta_e / size,
                    occupancy_change=delta_o / size,
                    entry=row["entry"] + delta_e / size,
                    occupancy=row["occupancy"] + delta_o / size,
                )
            )
    dump(out, "nesting", records)
    contrast = []
    for span in (28, 56):
        draw = scales(generate(n, box, span)[0])
        diff = draw[:, 6:7] - draw[:, :3]
        lo, hi = ci(diff[0], diff[1 : DRAWS + 1])
        for i in range(3):
            for q, key in enumerate(GROUPS):
                contrast.append(
                    dict(
                        days=span,
                        base=labels[i],
                        task=key,
                        delta=diff[0, i, q],
                        lower=lo[i, q],
                        upper=hi[i, q],
                        delete_min=diff[-4:, i, q].min(),
                        delete_max=diff[-4:, i, q].max(),
                    )
                )
    dump(out, "paired", contrast)


def exact(loss, flag):
    # Each circular translation is one pattern. The all-shift mean is the
    # expectation for uniform k-subsets even if successive days are dependent.
    n = len(flag)
    k = int(flag.sum())
    uniform = k * loss.mean(0)
    idx = (np.arange(n)[None, :] - np.arange(n)[:, None]) % n
    shift = np.einsum("ij,jk->ik", flag[idx], loss, optimize=False)
    z = np.sort(loss, axis=0)
    lower, upper = z[:k].sum(0), z[n - k :].sum(0)
    check(
        np.allclose(shift.mean(0), uniform, atol=1e-10)
        and (lower <= shift.min(0) + 1e-9).all()
        and (upper >= shift.max(0) - 1e-9).all(),
        "Extrema",
    )
    return np.stack(
        [shift[0], uniform, shift.min(0), shift.max(0), lower, upper], axis=1
    )


def exposure(signal, gap, cell):
    a = b = c = 0
    for t in np.unique(cell):
        keep = cell == t
        marked = keep & signal
        controls = keep & ~signal
        m = int(marked.sum())
        if m and controls.any():
            a += m
            b += int(gap[marked].sum())
            c += m * gap[controls].mean()
    return np.array([len(gap), signal.sum(), gap.sum(), gap[signal].sum(), a, b, c])


def summary(data):
    allrows = rows(data / "days.csv")
    byyear = []
    offset = 0
    for y in range(1975, 2026):
        start = dt.date(y, 1, 4)
        n = (dt.date(y + 1, 1, 1) - start).days
        part = allrows[offset : offset + n]
        offset += n
        dates = [start + dt.timedelta(days=i) for i in range(n)]
        check([str(d) for d in dates] == [r["date"] for r in part], "Daily order")
        mask = np.array(
            [[int(r[k]) for k in ("dst", "bz", "old_gap", "fresh_gap")] for r in part]
        )
        check(((mask == 0) | (mask == 1)).all(), "Risk flags")
        dst, bz, prior, gap = mask.T.astype(bool)
        s = np.array(
            [
                [
                    float(r[k])
                    for k in (
                        "W_D_entry",
                        "W_D_occupancy",
                        "O_W_entry",
                        "O_W_occupancy",
                    )
                ]
                for r in part
            ]
        )
        check((np.abs(s) <= 1).all(), "Brier differences")
        cell = 2 * np.array([d.month for d in dates]) + prior
        groups = []
        for sig in [dst, bz, gap]:
            info = exposure(sig, gap, cell)
            values = exact(s[:, 2:], sig)
            groups.extend([*info, *s[:, :2].sum(0), *values.ravel()])
        byyear.append(groups)
    check(offset == len(allrows), "Extra days")
    return np.array(byyear).reshape(51, 3, 21)


def estimands(x):
    d = x[..., :2, :]
    check((d[..., 4] > 0).all(), "No overlap in a resample")
    return np.stack(
        [
            100 * (d[..., 5] - d[..., 6]) / d[..., 4],
            1000 * (d[..., 9] - d[..., 10]) / d[..., 0],
            1000 * (d[..., 15] - d[..., 16]) / d[..., 0],
        ],
        axis=-1,
    )


def safe(a, b):
    return 100 * a / b if b else ""


def mechanisms(data, out):
    box = summary(data)
    records = []
    risk = []
    limits = []
    for period, left, right in [
        ("all", 1975, 2025),
        ("early", 1975, 1996),
        ("late", 1997, 2025),
    ] + [(str(y), y, y) for y in range(1975, 2026)]:
        u = box[left - 1975 : right - 1974]
        t = u.sum(0)
        for j, label in enumerate(["Dst", "Bz", "observed"]):
            n, k, g, hit, a, b, c = t[j, :7]
            if j != 2:
                risk.append(
                    dict(
                        period=period,
                        trigger=label,
                        n=int(n),
                        flagged=int(k),
                        gaps=int(g),
                        both=int(hit),
                        gap_flag_pct=safe(hit, k),
                        gap_other_pct=safe(g - hit, n - k),
                        supported=int(a),
                        adjusted_flag_pct=safe(b, a),
                        adjusted_other_pct=safe(c, a),
                        delta_pp=safe(b - c, a),
                    )
                )
            for q, event in enumerate(GROUPS[2:]):
                base = t[j, 7 + q]
                costs = t[j, 9 + 6 * q : 15 + 6 * q]
                vals = dict(
                    zip(
                        [
                            "triggered",
                            "uniform",
                            "shift_min",
                            "shift_max",
                            "min",
                            "max",
                        ],
                        1000 * (base + costs) / n,
                    )
                )
                records.append(
                    dict(
                        period=period,
                        trigger=label,
                        task=event,
                        n=int(n),
                        k=int(k),
                        intact=1000 * base / n,
                        **vals,
                        excess=1000 * (costs[0] - costs[1]) / n,
                    )
                )
        if len(u) == 1:
            continue
        primary = estimands(t)
        deletion = estimands(t - u)
        for L in (1, 2):
            chunks = np.add.reduceat(u, np.arange(0, len(u), L), axis=0)
            rng = np.random.default_rng(61473 + L)
            draw = chunks[rng.integers(len(chunks), size=(DRAWS, len(chunks)))].sum(1)
            lo, hi = ci(primary, estimands(draw))
            for j, key in enumerate(["Dst", "Bz"]):
                for q, e in enumerate(["gap_pp", "entry", "occupancy"]):
                    limits.append(
                        dict(
                            period=period,
                            years=L,
                            trigger=key,
                            task=e,
                            estimate=primary[j, q],
                            lower=lo[j, q],
                            upper=hi[j, q],
                            delete_min=deletion[:, j, q].min(),
                            delete_max=deletion[:, j, q].max(),
                        )
                    )
    dump(out, "coverage", risk)
    dump(out, "mechanisms", records)
    dump(out, "bands", limits)


def run(data, out):
    lock = read(HERE / "design.json")
    check(
        sha(HERE / "DESIGN.md") == lock["design"]
        and all(
            sha(HERE.parent / "refresh" / k) == h for k, h in lock["refresh"].items()
        ),
        "Frozen sources",
    )
    out.mkdir(parents=True, exist_ok=False)
    mechanisms(data, out)
    model(data, out)
    for r in rows(out / "bands.csv"):
        if r["period"] == "all" and r["years"] == "1":
            print(
                r["trigger"], r["task"], r["estimate"], "[", r["lower"], r["upper"], "]"
            )
    print("Verified 18,475 midnight targets and 11,592 entrant cases. See", out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--data", type=Path, default=HERE / "data")
    args = parser.parse_args()
    run(args.data, args.out)
