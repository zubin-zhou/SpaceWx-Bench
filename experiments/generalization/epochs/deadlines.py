"""Match an archived bulletin and a rolling model to exactly the same Kp deadline."""

from pathlib import Path
import json
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from fit import cli, archives, HERE, digest, require, hour, stamp, grid

DESIGN = "9763417f270e7e31b01d04f0522701e7553946304756ffbbd5180da3a312b954"


def comparison(time, x, z, y):
    use = np.isfinite(x) & np.isfinite(z)
    n = int(use.sum())
    if not n:
        return dict(n=0)
    changes = use & (x != z)
    key = time.year * 100 + (time.dayofyear - 1) // 28
    v = np.column_stack([np.abs(x - y), np.abs(z - y), (x - y) ** 2, (z - y) ** 2, np.ones(len(y))])
    v[~use] = 0
    blocks = pd.DataFrame(v).groupby(key).sum()

    def scores(t):
        a, b, c, d = (t[:, :4] / t[:, 4:]).T
        return a, b, np.sqrt(c), np.sqrt(d)

    a, b, c, d = [e.item() for e in scores(v.sum(axis=0, keepdims=True))]
    info = dict(
        n=n,
        mae_a=a,
        mae_b=b,
        mae_delta=a - b,
        rmse_a=c,
        rmse_b=d,
        rmse_delta=c - d,
        changed=int(changes.sum()),
        active=len(np.unique(key[changes])),
    )
    if info["active"] >= 2:
        gen = np.random.default_rng(140727)
        mat = []
        for yr in sorted(set(time.year)):
            total = int((blocks.index // 100 == yr).sum())
            mat.append(gen.multinomial(total, np.ones(total) / total, size=10000))
        draws = np.column_stack(mat) @ blocks.to_numpy()
        draws = draws[draws[:, 4] > 0]
        if len(draws) >= 9500:
            ax, bx, cx, dx = scores(draws)
            info["mae_lo"], info["mae_hi"] = np.quantile(ax - bx, [0.025, 0.975])
            info["rmse_lo"], info["rmse_hi"] = np.quantile(cx - dx, [0.025, 0.975])
    return info


def match(issues, updates, mode):
    data = updates.merge(
        issues[["issue_utc", "target_utc"]], on="target_utc", validate="many_to_one"
    )
    candidates = data.loc[data.scheduled_utc <= data.issue_utc].copy()
    ok = candidates.issued_utc.notna() & (candidates.issued_utc <= candidates.issue_utc)
    if mode == "modified":
        ok &= candidates.modified_utc <= candidates.issue_utc
    last = candidates.loc[ok].sort_values("cycle").drop_duplicates("target_utc", keep="last")
    d = issues.merge(
        last[["target_utc", "kp_thirds", "scheduled_utc", "issued_utc"]],
        how="left",
        on="target_utc",
        validate="one_to_one",
    )
    chosen = d.issued_utc.notna()
    require(
        (d.issued_utc[chosen] <= d.issue_utc[chosen]).all()
        and (d.scheduled_utc[chosen] <= d.issue_utc[chosen]).all(),
        "Not yet issued",
    )
    d["structural"] = ~d.target_utc.isin(candidates.target_utc)
    d["bulletin"] = d.kp_thirds / 3
    return d


def main(args):
    require(digest(HERE / "deadlines.md") == DESIGN, "Bridge protocol")
    for n, h in json.loads((HERE.parent / "kp/panel.json").read_bytes()).items():
        require(digest(args.data / n) == h, "Kp panel identity")
    seal = json.loads((args.out / "forecast.json").read_bytes())
    require(digest(args.out / "recent.csv") == seal["files"]["recent"], "Tree seal")
    x = pd.read_csv(args.out / "recent.csv", float_precision="round_trip")
    updates = pd.read_csv(args.data / "updates.csv")
    obs = pd.read_csv(args.data / "observations.csv")
    start, _, kp = archives(args, "recent")
    t = np.arange(hour(2023), hour(2026), 3)
    require(
        obs.target_utc.tolist() == [stamp(i) for i in t]
        and np.array_equal(kp[t - start], obs.kp_thirds.to_numpy() / 3),
        "OMNI versus GFZ",
    )
    coverage, metrics, alert, years = [], [], [], []
    for lead in (24, 48, 72):
        q = x[(x.task == "Kp") & (x.lead == lead)]
        clock = np.concatenate([grid("recent", y, "Kp", lead) for y in range(2023, 2026)])
        require(
            q.issue_utc.tolist() == [stamp(i) for i in clock]
            and q.target_utc.tolist() == [stamp(i + lead) for i in clock],
            "Kp clocks",
        )
        for mode in ("header", "modified"):
            d = match(q, updates, mode)
            y = kp[clock + lead - start]
            z = d.bulletin
            ready = z.notna()
            age = (
                pd.to_datetime(d.target_utc[ready], utc=True)
                - pd.to_datetime(d.issued_utc[ready], utc=True)
            ).dt.total_seconds() / 3600
            prefix = dict(mode=mode, lead=lead)
            coverage.append(
                dict(
                    **prefix,
                    scheduled=len(y),
                    not_scheduled=int(d.structural.sum()),
                    no_copy=int((~ready & ~d.structural).sum()),
                    with_copy=int(ready.sum()),
                    mean_lead=age.mean(),
                    min_lead=age.min(),
                    max_lead=age.max(),
                    strict_missing=int(d.strict.isna().sum()),
                    substitutions=int((ready & d.strict.isna()).sum()),
                )
            )
            policy = dict(
                native=d.native,
                bulletin=z,
                strict=d.strict.fillna(d.climate),
                insert=d.strict.fillna(z).fillna(d.climate),
                first=z.fillna(d.native),
                mix=((z + d.native) / 2).fillna(d.native),
                climate=d.climate,
            )
            time = pd.DatetimeIndex(pd.to_datetime(d.issue_utc, utc=True))
            for a, b in [
                ("native", "bulletin"),
                ("insert", "strict"),
                ("insert", "native"),
                ("first", "native"),
                ("mix", "native"),
                ("native", "climate"),
            ]:
                r = dict(**prefix, a=a, b=b)
                left, right = policy[a].to_numpy(), policy[b].to_numpy()
                metrics.append(dict(**r, **comparison(time, left, right, y)))
                for yr in [2023, 2024, 2025]:
                    m = time.year == yr
                    years.append(dict(**r, year=yr, **comparison(time[m], left[m], right[m], y[m])))
                good = np.isfinite(left) & np.isfinite(right)
                for k in [15, 14]:
                    positive = y >= k / 3
                    for name, v in [("a", left), ("b", right)]:
                        fire = v >= k / 3
                        alert.append(
                            dict(
                                **r,
                                entry=name,
                                threshold_thirds=k,
                                n=int(good.sum()),
                                hits=int((good & fire & positive).sum()),
                                misses=int((good & ~fire & positive).sum()),
                                false_alarms=int((good & fire & ~positive).sum()),
                                correct_negatives=int((good & ~fire & ~positive).sum()),
                            )
                        )
    args.tables.mkdir(exist_ok=False, parents=True)
    for title, rows in [
        ("coverage", coverage),
        ("metrics", metrics),
        ("alerts", alert),
        ("annual", years),
    ]:
        pd.DataFrame(rows).to_csv(
            args.tables / (title + ".csv"),
            mode="x",
            index=False,
            float_format="%.12g",
            lineterminator="\n",
        )
    print("Compared 8768 GFZ and OMNI verifications and six deadline panels")


if __name__ == "__main__":
    p = cli()
    for key in ("data", "tables"):
        p.add_argument("--" + key, type=Path, required=True)
    with threadpool_limits(limits=1):
        main(p.parse_args())
