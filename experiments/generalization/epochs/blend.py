"""Score fixed mixtures and endpoint contrasts on the original rolling D2 calendar."""

from pathlib import Path
import json
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from weighted import apply_counts
from fit import (
    HERE,
    PROTOCOL,
    TASKS,
    OFFSET,
    K,
    prior,
    grid,
    archives,
    label,
    stamp,
    cli,
    digest,
    require,
)
from evaluate import read, policy, N

DESIGN = "22d1cd2895bfbf65c4ed27b302e5991d7eddb89d8f7eceb7d23e97b1ca2ef9b8"
EDGES = [
    ("aligned", "now"),
    ("aligned", "mean"),
    ("aligned", "shifted"),
    ("mean", "now"),
    ("shifted", "now"),
]


def candidates(panel):
    """Build the three alternative values without outcomes, including the same-issue control."""
    common = policy(panel)
    lookup = panel.set_index(["issue_utc", "lead"], verify_integrity=True)
    keep = common.used.isin([48, 72]).to_numpy()
    who = np.flatnonzero(keep)
    earlier = np.where(common.used == 48, common.t48, common.t72)[keep]
    k = common.used.to_numpy()[keep]

    def extract(offset):
        index = pd.MultiIndex.from_arrays([earlier, k - offset])
        return lookup.loc[index].reset_index()

    donor, control = extract(0), extract(24)
    require(
        np.array_equal(donor.strict, common.stale.to_numpy()[keep])
        and np.array_equal(donor.target_utc, common.target_utc.to_numpy()[keep]),
        "Wrong donor",
    )
    gap = pd.to_datetime(donor.target_utc, utc=True) - pd.to_datetime(control.target_utc, utc=True)
    require(
        gap.eq(pd.Timedelta(days=1)).all()
        and (donor.issue_utc == control.issue_utc).all()
        and (donor.missing == 0).all()
        and (control.missing == 0).all()
        and np.all(earlier < common.issue_utc.to_numpy()[keep]),
        "Invalid shifted control",
    )
    options = dict(
        aligned=donor.strict.to_numpy(),
        mean=donor.climate.to_numpy(),
        shifted=control.strict.to_numpy(),
    )
    require(np.isfinite(list(options.values())).all(), "Incomplete candidate")
    return common, who, options


def draws(time):
    """One draw plan for every fit and comparator within a panel."""
    for unit, bucket in (
        ("block", time.year * 100 + (time.dayofyear - 1) // 28),
        ("year", time.year),
    ):
        keys, inv = np.unique(bucket, return_inverse=True)
        group = keys // 100 if unit == "block" else np.zeros_like(keys)
        rng = np.random.default_rng(140727)
        mult = []
        for year in np.unique(group):
            size = int((group == year).sum())
            mult.append(rng.multinomial(size, np.full(size, 1 / size), size=N))
        yield unit, inv, np.column_stack(mult)
        if unit == "year":
            delete = 1 - np.eye(len(keys), dtype=int)
            yield "delete", inv, delete


def resample(values, plan):
    estimates = {"est": values.mean(axis=0)}
    for name, inv, counts in plan:
        total = np.zeros((counts.shape[1], values.shape[1] + 1))
        np.add.at(total, inv, np.column_stack([values, np.ones(len(values))]))
        sim = apply_counts(counts, total)
        estimates[name] = sim[:, :-1] / sim[:, -1:]
    return estimates


def compare(panel, base, calendar, who, options, y, plan, annual, mixes, curves, support):
    event = panel["task"] == "entry"

    def score(v):
        return v if event else np.sqrt(v)

    b = calendar.strict.fillna(calendar[base]).to_numpy()
    a = {"now": b}
    for name, vals in options.items():
        a[name] = b.copy()
        a[name][who] = vals
    keys = list(a)
    values = np.column_stack(list(a.values()))
    require(np.isfinite(values).all(), "Incomplete service")
    if event:
        require(((0 <= values) & (values <= 1)).all(), "Probability outside [0,1]")
    diff = values - b[:, None]
    sq = (values - y[:, None]) ** 2
    # Direct half-weight scoring, independent of the continuum formula.
    half = ((values + b[:, None]) / 2 - y[:, None]) ** 2
    require(
        np.allclose(half, 0.5 * (sq + sq[:, [0]]) - 0.25 * diff**2, atol=1e-10, rtol=2e-13),
        "Quadratic identity",
    )
    info = dict(**panel, base=base, metric="Brier" if event else "RMSE")
    year = pd.DatetimeIndex(calendar.issue_utc).year
    for yr in np.unique(year):
        z = year == yr
        for j, name in enumerate(keys):
            annual.append(
                dict(
                    **info,
                    year=int(yr),
                    candidate=name,
                    n=int(z.sum()),
                    from48=int((z & (calendar.used == 48)).sum()),
                    from72=int((z & (calendar.used == 72)).sum()),
                    full=score(sq[z, j].mean()),
                    half=score(half[z, j].mean()),
                    sum_sq=sq[z, j].sum(),
                    sum_sq_half=half[z, j].sum(),
                    sum_q=(diff[z, j] ** 2).sum(),
                )
            )
    for k in (48, 72):
        mask = calendar.used == k
        for j, name in enumerate(keys):
            delta = half[mask, j] - sq[mask, 0]
            support.append(
                dict(
                    **info,
                    lead=k,
                    candidate=name,
                    n=int(mask.sum()),
                    changed=int(np.count_nonzero(diff[mask, j])),
                    improved=int((delta < 0).sum()),
                    worse=int((delta > 0).sum()),
                    positives=int(y[mask].sum()) if event else None,
                    sum_sq=sq[mask, j].sum(),
                    sum_sq_half=half[mask, j].sum(),
                    sum_q=(diff[mask, j] ** 2).sum(),
                )
            )
    raw = resample(np.column_stack([sq, half, diff**2]), plan)
    # Final index is service. Three slabs hold endpoint loss, midpoint loss and Q.
    z = {k: np.split(v, 3, axis=-1) for k, v in raw.items()}
    for left, right in EDGES:
        i = keys.index(left)
        j = keys.index(right)
        common = dict(
            **info,
            a=left,
            b=right,
            n=len(y),
            eligible=len(who),
            different=int(np.count_nonzero(values[:, i] != values[:, j])),
        )
        for slab, wt in enumerate((1.0, 0.5)):
            row = dict(**common, weight=wt)
            for kind, (full, mid, q) in z.items():
                loss = mid if slab else full
                first, second = score(loss[..., i]), score(loss[..., j])
                delta = first - second
                if kind == "est":
                    row.update(
                        a_score=first,
                        b_score=second,
                        delta=delta,
                        sum_a=loss[i] * len(y),
                        sum_b=loss[j] * len(y),
                    )
                else:
                    row[kind + "_lo"], row[kind + "_hi"] = np.quantile(
                        delta, [0, 1] if kind == "delete" else [0.025, 0.975]
                    )
            mixes.append(row)
        row = dict(**common)
        for kind, (full, mid, q) in z.items():
            d = full[..., i] - full[..., j]
            qdiff = q[..., i] - q[..., j]
            slope = d - qdiff
            require(
                np.allclose(0.25 * (slope + d), mid[..., i] - mid[..., j], atol=1e-8, rtol=1e-10),
                "Contrast identity",
            )
            if kind == "est":
                row.update(d=d, q_diff=qdiff, q_a=q[i], q_b=q[j], left_limit=slope)
            else:
                quantiles = [0, 1] if kind == "delete" else [0.025, 0.975]
                for k, v in (("d", d), ("left", slope)):
                    row[kind + "_" + k + "_lo"], row[kind + "_" + k + "_hi"] = np.quantile(
                        v, quantiles
                    )
                if kind == "block":
                    # Per-contrast unstudentized simultaneous envelope for the affine factor.
                    sup = np.maximum(np.abs(d - row["d"]), np.abs(slope - row["left_limit"]))
                    r = np.quantile(sup, 0.95)
                    row.update(
                        radius95=r,
                        min_lower=min(row["d"], row["left_limit"]) - r,
                        max_upper=max(row["d"], row["left_limit"]) + r,
                    )
        curves.append(row)


def run(args):
    meta = json.loads((args.out / "forecast.json").read_bytes())
    require(
        digest(HERE / "blend.md") == DESIGN
        and meta["protocol"] == PROTOCOL == digest(HERE / "protocol.md")
        and len(meta["folds"]) == 234,
        "Design or fits",
    )
    annual, mixes, curves, support = [], [], [], []
    for era, (start, stop) in prior.BENCH.items():
        path = args.out / (era + ".csv")
        require(digest(path) == meta["files"][era], "Forecast seal")
        d = read(path)
        require(d.era.eq(era).all() and (d.strict.isna() == (d.missing > 0)).all(), "Gates")
        first, x, kp = archives(args, era)
        for task in TASKS:
            panel = d[d.task == task]
            for k in K:
                times = np.concatenate([grid(era, yr, task, k) for yr in range(start, stop + 1)])
                f = panel[panel.lead == k]
                require(
                    f.issue_utc.tolist() == [stamp(v) for v in times]
                    and f.target_utc.tolist() == [stamp(v + k - OFFSET[task]) for v in times],
                    "Calendar",
                )
                if k == 24:
                    ix = times[16:] - first
            common, who, options = candidates(panel)
            require(
                common.issue_utc.tolist() == [stamp(v + first) for v in ix], "Initial horizon seam"
            )
            bases = ["native", "inclusive", "linear", "climate"]
            if task == "Dst":
                common["persistence"] = x[ix - 2, 0]
                bases.insert(0, "persistence")
            plan = list(draws(pd.DatetimeIndex(common.issue_utc)))
            y = label(task, ix, 24, x[:, 0], kp)
            for b in bases:
                compare(
                    dict(era=era, task=task),
                    b,
                    common,
                    who,
                    options,
                    y,
                    plan,
                    annual,
                    mixes,
                    curves,
                    support,
                )
        print("Fixed mixtures", era, flush=True)
    args.tables.mkdir(exist_ok=False, parents=True)
    for name, records in [
        ("annual", annual),
        ("mixtures", mixes),
        ("curves", curves),
        ("donors", support),
    ]:
        pd.DataFrame(records).to_csv(
            args.tables / (name + ".csv"),
            mode="x",
            index=False,
            lineterminator="\n",
            float_format="%.12g",
        )
        print(name, len(records))


if __name__ == "__main__":
    p = cli()
    p.add_argument("--tables", type=Path, required=True)
    with threadpool_limits(limits=1):
        run(p.parse_args())
