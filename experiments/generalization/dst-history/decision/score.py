"""Evaluate the next quarter only after all validation choices are sealed."""
import json
import numpy as np

from choose import EPS, SELECTORS, panel_inputs
from prepare import (BENCH, cli, digest, now, quarterly, records, require,
                     save, stamp, table)

STRATEGIES = SELECTORS + ("always_t", "always_r", "oracle")


def interval(totals, length):
    """Resample whole years of losses and counts, with fixed decisions."""
    n = len(totals)
    if n < 5:
        return None, None
    rng = np.random.default_rng(314159)
    start = rng.integers(n, size=(10000, (n + length - 1)//length))
    ix = ((start[:, :, None] + np.arange(length)) % n).reshape(10000, -1)[:, :n]
    total = totals[ix].sum(axis=1)
    delta = np.sqrt(total[:, 0]/total[:, 2]) - np.sqrt(total[:, 1]/total[:, 2])
    return tuple(np.quantile(delta, [.025, .975]))


def levels(loss, keep):
    return {k: float(np.sqrt(loss[k][keep].mean())) for k in STRATEGIES}


def evaluate(era, args, choices):
    t, a, b, first, values = panel_inputs(era, args)
    y = values[t+24-first]
    fallback = values[t-2-first]
    require(np.isfinite([y, fallback, b]).all(), "Missing Dst or dense forecast")
    common = np.isfinite(a)
    sq = {"T": (np.where(common, a, fallback)-y)**2, "R": (b-y)**2}
    require(np.isfinite(list(sq.values())).all(), "Nonfinite squared error")
    loss = {k: np.full(len(y), np.nan) for k in STRATEGIES}
    test_year = np.zeros(len(y), int)
    changes = np.zeros(len(y), bool)
    outcomes = []
    dates = list(quarterly(era))
    require(len(dates) == len(choices), "Wrong number of decisions")
    for (yr, qtr, q, end), row in zip(dates, choices):
        require(row["test_first"] == stamp(q) and row["test_last"] == stamp(end-3), "Quarter mismatch")
        keep = (t >= q) & (t < end)
        require(not test_year[keep].any() and keep.sum() == (end-q)//3, "Coverage failure")
        test_year[keep] = yr
        changes[keep] = row["common"] != row["service"]
        best = min(("R", "T"), key=lambda k: sq[k][keep].mean())
        deployed = {k: row[k] for k in SELECTORS}
        deployed.update(always_t="T", always_r="R", oracle=best)
        for method, pick in deployed.items():
            loss[method][keep] = sq[pick][keep]
        change = float((loss["service"][keep]-loss["common"][keep]).mean())
        outcomes.append(dict(era=era, year=yr, quarter=qtr, n=int(keep.sum()),
                            paired=int((keep & common).sum()), **deployed, delta_mse=change,
                            **{k+"_rmse": v for k, v in levels(loss, keep).items()}))
    active = test_year != 0
    require(np.array_equal(active, t >= dates[0][2]), "Test grid changed")
    years = np.unique(test_year[active])
    totals, annual, omit = [], [], []
    for year in years:
        keep = test_year == year
        values_by_rule = levels(loss, keep)
        annual.append(dict(era=era, year=int(year), n=int(keep.sum()), **values_by_rule,
                           gap=values_by_rule["service"]-values_by_rule["common"]))
        totals.append([loss["service"][keep].sum(), loss["common"][keep].sum(), keep.sum()])
        rest = levels(loss, active & ~keep)
        omit.append(rest["service"]-rest["common"])
    lo, hi = interval(np.array(totals), 1)
    lo2, hi2 = interval(np.array(totals), 2)
    rmse = levels(loss, active)
    gap = rmse["service"] - rmse["common"]
    delta = loss["service"]-loss["common"]
    components = [float(delta[active & mask].sum()/active.sum()) for mask in (common, ~common)]
    require(abs(sum(components) - (rmse["service"]**2 - rmse["common"]**2)) < 1.e-8,
            "Incomplete decomposition")
    regret = {k+"_regret": rmse[k]**2-rmse["oracle"]**2 for k in STRATEGIES[:-1]}
    require(min(regret.values()) > -EPS, "Impossible oracle")
    summary = dict(era=era, years=len(years), n=int(active.sum()), incomplete=int((active & ~common).sum()),
          quarters=len(outcomes), disagreements=sum(r["service"] != r["common"] for r in outcomes),
          affected=int(changes.sum()), service_wins=sum(r["delta_mse"] < -EPS for r in outcomes),
          common_wins=sum(r["delta_mse"] > EPS for r in outcomes),
          no_common=sum(int(r["no_common"]) for r in choices),
          control_difference=sum(r["common"] != r["control_choice"] for r in choices),
          **{k+"_chooses_t": sum(r[k] == "T" for r in choices) for k in SELECTORS},
          **rmse, gap=gap, lower=lo, upper=hi, two_year_lower=lo2, two_year_upper=hi2,
          omit_low=min(omit), omit_high=max(omit),
          complete_mass=components[0], incomplete_mass=components[1], **regret)
    return summary, annual, outcomes


def main(args):
    record = json.loads((args.out / "choice-seal.json").read_bytes())
    require(record["forecasts"] == digest(args.out/"forecast-seal.json")
            and record["choices"] == digest(args.out/"choices.csv"), "Decision seal")
    choices = records(args.out / "choices.csv")
    require(len(choices) == record["n"] == 92, "Decision count")
    summaries, annual, quarters = [], [], []
    for era in BENCH:
        s, a, q = evaluate(era, args, [v for v in choices if v["era"] == era])
        summaries.append(s)
        annual.extend(a)
        quarters.extend(q)
    files = {}
    for name, data in (("quarterly.csv", quarters), ("annual.csv", annual), ("summary.csv", summaries)):
        table(args.out/name, data)
        files[name] = digest(args.out/name)
    save(args.out/"scores.json", dict(choices=digest(args.out/"choice-seal.json"),
                                     files=files, scored_utc=now()))
    print("Scored", len(quarters), "test quarters. Run verify.py before interpretation.")


if __name__ == "__main__":
    main(cli(__doc__))
