"""Check archived aggregation rules and evaluate annual choices on the complete aligned grid.

No training or raw Dst values are required for this step. See audit.md and blocks.py.
"""

from argparse import ArgumentParser
from collections import defaultdict
import csv
from datetime import datetime, timedelta
from functools import lru_cache
from hashlib import sha256
import json
import math
import sys
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from rules import schedule, cutoff, check_weight, need, read

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "epochs"))
from weighted import apply_counts

STATS = ("s0", "ga", "gm", "aa", "am", "mm")
STATIC = {"immediate": (0.0, 0.0), "replace": (1.0, 0.0), "half": (0.5, 0.0), "shrink": (0.0, 0.5)}
METHODS = (*STATIC, "learn_old", "learn_mean", "both")
PAIRS = [
    ("both", "learn_mean"),
    ("both", "immediate"),
    ("both", "replace"),
    ("both", "half"),
    ("both", "shrink"),
    ("both", "learn_old"),
    ("learn_old", "learn_mean"),
    ("learn_old", "immediate"),
    ("learn_mean", "immediate"),
    ("replace", "immediate"),
    ("half", "immediate"),
    ("shrink", "immediate"),
    ("half", "shrink"),
]
N = 10_000


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def records(p):
    with p.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def write(p, rows):
    with p.open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(
            f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)), lineterminator="\n"
        )
        w.writeheader()
        for r in rows:
            cells = {}
            for k, v in r.items():
                if isinstance(v, (float, np.floating)):
                    need(math.isfinite(v), "Nonfinite output")
                    v = format(v, ".12g")
                cells[k] = v
            w.writerow(cells)
    print(p.name, len(rows))


def groups(last):
    batches = {
        "added": (*range(1985, 1997), *range(2010, 2023)),
        "1985-96": tuple(range(1985, 1997)),
        "2010-22": tuple(range(2010, 2023)),
        "1980-84": tuple(range(1980, 1985)),
        "1997-2009": tuple(range(1997, 2010)),
        "2023-25": tuple(range(2023, 2026)),
        "1980-2025": tuple(range(1980, 2026)),
        "1975-2025": tuple(range(1975, 2026)),
    }
    # The 2026 partial year has a single annual row.
    batches.update({str(y): (y,) for y in range(1975, last + 1)})
    return batches


def source(basis):
    m = json.loads((basis / "summary.json").read_bytes())
    need(m["first"] == 1975 and m["last"] in (2025, 2026), "Invalid date range")
    need(m["protocol"] == digest(HERE / "protocol.md"), "Locked experiment changed")
    need(m["policy"] == digest(basis / "weights.csv"), "Policy mismatch")
    need(set(m["files"]) == {"blocks.csv", "horizons.csv"}, "Summary inputs")
    for file, h in m["files"].items():
        need(digest(basis / file) == h, file + " mismatch")
    return m


def load_blocks(basis, last):
    blocks = defaultdict(list)
    for r in records(basis / "blocks.csv"):
        key = int(r["year"]), r["task"], r["fallback"]
        number = [int(r[name]) for name in ("block", "trainable", "n", "failed", "use48", "use72")]
        block, ok, n, failed, p, q = number
        need(0 < n <= 224 and 0 <= p + q <= failed <= n and min(p, q, block) >= 0, "Block counts")
        need(ok == int(r["last_release"] < cutoff(key[0] + 1)), "Release split")
        moments = np.asarray([float(r[k]) for k in STATS])
        s, ga, gm, aa, am, mm = moments
        mat = np.array([[s, ga, gm], [ga, aa, am], [gm, am, mm]])
        need(
            np.isfinite(mat).all() and np.linalg.eigvalsh(mat).min() >= -1e-8 * max(1, s, aa, mm),
            "Invalid quadratic",
        )
        blocks[key].append((block, ok, r["last_release"], np.array([n, failed, p, q, *moments])))
    for (y, t, b), vals in blocks.items():
        start = datetime(y, 1, 1)
        stop = datetime(y + 1, 1, 1) if y != 2026 else datetime(2026, 10, 1)
        extra = 1 if t == "entry" else (4 if t == "Kp" else 2)
        n = 8 * ((stop - start).days - 3) + int(t == "entry")
        total = 0
        seen = set()
        for block, ok, stamp, arr in vals:
            issue = start + timedelta(hours=48 + 3 * total)
            total += int(arr[0])
            end = start + timedelta(hours=45 + 3 * total)
            release = timedelta(hours=24 + extra)
            need(
                (block, ok) not in seen
                and (issue - start).days // 28 == block == (end - start).days // 28,
                "Noncanonical block",
            )
            need(
                stamp == (end + release).strftime("%Y-%m-%dT%H:%M:%SZ")
                and int((issue + release).year == y and (issue + release) < datetime(y, 12, 5))
                == ok,
                "Release mismatch",
            )
            seen.add((block, ok))
        need(n == total, "Incomplete annual panel")
    annual = {(t, b) for _, t, b in schedule(last)}
    roster = {(y, t, b) for y in range(1975, last + 1) for t, b in annual}
    need(set(blocks) == roster, "Incomplete decision coverage")
    return blocks


def kkt(stats, rule, vertices):
    """First-order certificate on a closed line segment or triangle."""
    u, v = check_weight(*rule)
    _, ga, gm, aa, am, mm = stats
    g = np.array([ga + aa * u + am * v, gm + am * u + mm * v])
    margin = min(float(g @ np.asarray((x - u, y - v))) for x, y in vertices)
    scale = max(1.0, max(abs(stats[1:])))
    need(margin >= -1.0e-10 * scale, "Improving feasible direction")
    return max(0.0, -margin / scale)


def rules(basis, blocks):
    weights = {}
    error = 0.0
    for r in records(basis / "weights.csv"):
        y, t, b = int(r["year"]), r["task"], r["fallback"]
        key = y, t, b
        need(
            key not in weights and int(r["first_year"]) == y - 5 and r["cutoff"] == cutoff(y),
            "Policy dates",
        )
        training = [
            (stamp, vec)
            for yy in range(y - 5, y)
            for _, ok, stamp, vec in blocks[yy, t, b]
            if yy < y - 1 or ok
        ]
        sums = np.sum([v for _, v in training], axis=0)
        need(
            sums[0] == int(r["n"]) and sums[2] + sums[3] == int(r["eligible"]), "Learning coverage"
        )
        need(max(s for s, _ in training) == r["latest_release"] < cutoff(y), "Training deadline")
        params = dict(
            learn_old=(float(r["old"]), 0.0),
            learn_mean=(0.0, float(r["mean"])),
            both=(float(r["both_old"]), float(r["both_mean"])),
        )
        for name, rule in params.items():
            verts = [(0.0, 0.0)]
            if name != "learn_mean":
                verts.append((1.0, 0.0))
            if name != "learn_old":
                verts.append((0.0, 1.0))
            error = max(error, kkt(sums[4:], rule, verts))
        weights[key] = params
    need(set(weights) == set(schedule(2026)), "Sealed weight coverage")
    return weights, error


def curve(u, v):
    return np.array([1, 2 * u, 2 * v, u * u, 2 * u * v, v * v])


def loss_blocks(blocks, rules, extra):
    """Evaluate fixed annual rules on each block. No score-dependent choices."""
    losses = {}
    for key, values in blocks.items():
        params = {**STATIC, **rules.get(key, {})}
        if extra is not None and key[0] >= 1980:
            params["user"] = extra.get(key, (0.0, 0.0))
        aligned = np.zeros((max(x[0] for x in values) + 1, 10))
        for i, _, _, row in values:
            aligned[i] += row
        coef = np.array([curve(*p) for p in params.values()])
        # The six coefficients are ordered. Separate the multiply and add so
        # the last digits do not depend on the local matrix-product kernel.
        s = np.zeros((len(aligned), len(coef)))
        for j in range(6):
            s += aligned[:, 4 + j, None] * coef[None, :, j]
        need((s >= -1.0e-8).all(), "Negative squared loss")
        losses[key] = (aligned[:, :4], dict(zip(params, s.clip(min=0).T, strict=True)))
    return losses


@lru_cache(maxsize=1)
def design(size):
    # The same calendar draws apply to all variables with the same block roster.
    rng = np.random.default_rng(141219)
    pieces = [rng.multinomial(n, np.full(n, 1.0 / n), size=N) for n in size]
    block = np.column_stack(pieces).astype(float)
    if len(size) == 1:
        return block, None
    n = len(size)
    return block, rng.multinomial(n, np.full(n, 1.0 / n), size=N).astype(float)


def evaluate(x, event):
    z = x[..., 1:] / x[..., 0, None]
    return z if event else np.sqrt(z)


def rows(label, years, t, b, values, user):
    methods = (
        list(STATIC) if years[0] < 1980 else list(METHODS) + (["user"] if user is not None else [])
    )
    pairs = [p for p in PAIRS if set(p) <= set(methods)]
    if "user" in methods:
        pairs.extend(("user", name) for name in ("immediate", "learn_mean", "both"))
    size = tuple(len(values[y, t, b][0]) for y in years)
    block_draws, year_draws = design(size)
    chunks = []
    for y in years:
        coverage, sums = values[y, t, b]
        chunks.append(np.column_stack([coverage[:, 0], *[sums[key] for key in methods]]))
    z = np.vstack(chunks)
    annual = np.stack([part.sum(0) for part in chunks])
    counts = np.sum([values[y, t, b][0].sum(0) for y in years], axis=0).astype(int)
    event = t == "entry"
    observed = evaluate(z.sum(0), event)
    block = evaluate(apply_counts(block_draws, z), event)
    if year_draws is not None:
        full = evaluate(apply_counts(year_draws, annual), event)
        delete = evaluate(annual.sum(0) - annual, event)
    meta = dict(
        period=label,
        task=t,
        fallback=b,
        years=len(years),
        blocks=len(z),
        n=counts[0],
        failed=counts[1],
        use48=counts[2],
        use72=counts[3],
    )
    if user is not None and "user" in methods:
        meta["submitted_years"] = sum((y, t, b) in user for y in years)
    score = [
        dict(**meta, method=name, metric="brier" if event else "rmse", score=observed[j])
        for j, name in enumerate(methods)
    ]
    out = []
    for a, c in pairs:
        i, j = methods.index(a), methods.index(c)
        # Suppress variation if the only discrepancy is roundoff in a loss sum.
        active = lambda data: int(
            (~np.isclose(data[:, i + 1], data[:, j + 1], rtol=1e-13, atol=1e-13)).sum()
        )
        nblock, nyear = active(z), active(annual)
        r = dict(
            **meta,
            a=a,
            b=c,
            delta=observed[i] - observed[j],
            active_blocks=nblock,
            active_years=nyear,
        )
        if nblock >= 2:
            r["low"], r["high"] = np.quantile(block[:, i] - block[:, j], [0.025, 0.975])
        if year_draws is not None:
            if nyear >= 2:
                r["year_low"], r["year_high"] = np.quantile(full[:, i] - full[:, j], [0.025, 0.975])
            diff = delete[:, i] - delete[:, j]
            r.update(delete_min=diff.min(), delete_max=diff.max())
        out.append(r)
    return score, out


def leads(basis, last):
    index = defaultdict(list)
    for r in records(basis / "horizons.csv"):
        index[r["task"], int(r["lead"]), r["model"]].append(r)
    need(len(index) == 45 and all(len(v) == last - 1974 for v in index.values()), "Lead roster")
    out = []
    for label, years in groups(last).items():
        for (t, k, m), vals in index.items():
            selected = [v for v in vals if int(v["year"]) in years]
            need(len(selected) == len(years), "Empty horizon")
            total = lambda key: math.fsum(float(x[key]) for x in selected)
            n = int(total("direct"))
            r = dict(period=label, task=t, lead=k, model=m, scheduled=int(total("scheduled")), n=n)
            if n and t == "entry":
                r.update(
                    brier=total("sq") / n,
                    positive=int(total("positives")),
                    mean_probability=total("predicted") / n,
                )
            elif n:
                r.update(rmse=math.sqrt(total("sq") / n), mae=total("absolute") / n)
            out.append(r)
    return out


def run(a):
    m = source(a.basis)
    last = m["last"]
    submitted_digest = digest(a.submit) if a.submit else None
    user = read(a.submit, last) if a.submit else None
    if a.submit:
        need(digest(a.submit) == submitted_digest, "Submission changed during validation")
    blocks = load_blocks(a.basis, last)
    params, max_error = rules(a.basis, blocks)
    losses = loss_blocks(blocks, params, user)
    scores, contrasts = [], []
    for label, years in groups(last).items():
        for t, b in dict.fromkeys((t, b) for _, t, b in schedule(last)):
            s, c = rows(label, years, t, b, losses, user)
            scores.extend(s)
            contrasts.extend(c)
    a.out.mkdir(exist_ok=False, parents=True)
    write(a.out / "annual_leads.csv", leads(a.basis, last))
    write(a.out / "services.csv", scores)
    write(a.out / "contrasts.csv", contrasts)
    print("Weight checks", 3 * len(params), "max relative directional violation", max_error)
    if a.audit:
        with a.audit.open("x", encoding="utf8", newline="\n") as f:
            json.dump(
                dict(
                    status="passed",
                    first=1975,
                    last=last,
                    checks=3 * len(params),
                    blocks=m["blocks"],
                    max_relative_violation=max_error,
                    submitted=len(user) if user is not None else None,
                    submission_sha256=submitted_digest,
                    basis_sha256=digest(a.basis / "summary.json"),
                    output={p.name: digest(p) for p in sorted(a.out.glob("*.csv"))},
                ),
                f,
                indent=2,
            )
            f.write("\n")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("basis", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--submit", type=Path, help="Optional CSV generated with rules.py")
    p.add_argument("--audit", type=Path)
    with threadpool_limits(limits=1):
        run(p.parse_args())
