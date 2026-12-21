# How much could a first-place exclusion matter?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

[Analysis plan on known outcomes](near-first-design.md) · [Small example](../../support/examples/shared-verification/README.md#how-close-can-a-pair-get) · [Scoring interface](../../support/reproduce/CALENDAR.md#compare-two-fallbacks-or-several-entries) · Full pairs · Counts

In the [three-entry study](README.md), the two rules use either 400 km/s or the latest eligible speed with 400 as backup. R and S apply the same autoregression under relaxed and strict input conditions. M takes a trailing median. For each rule, nominate an entry that could win under some assignment of missing speeds. Ask how close **both** entries can get to first place using the **same** assignment. In this post hoc analysis the scores and ranking margins were known before we recorded the method for summarizing their size.

## What changes with the tolerance?

Each row below counts candidate pairs across related schedules. The main range is 125–1,000 km/s. A strict exclusion means the two entries cannot both be sole winners. Each remaining column counts exclusions where every assignment forces at least one nomination to lose by more than the specified RMSE tolerance.

| Panel | Nominated pairs | Strict exclusions | Over 0.1 km/s | Over 1 km/s | Over 5 km/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Solar Orbiter | 90 | 15 | 10 | 0 | 0 |
| Parker Solar Probe | 225 | 36 | 28 | 0 | 0 |
| Later Solar Orbiter arc | 46 | 7 | 7 | 4 | 0 |
| Pioneer Venus Orbiter | 225 | 23 | 23 | 0 | 0 |
| **All** | **586** | **81** | **68** | **4** | **0** |

For each of the other **77** exclusions we constructed a set of speeds bringing both nominations within 1 km/s of the best entry under the corresponding rule. Each pair can use a different completion. We found a definite answer at all three illustrative tolerances. In general the bounds may leave an answer open. These are not physical performance requirements.

* For 52 of 197 nominations of the same service twice, strict wins conflict. For different services the count is 29 of 389. All four cases exceeding 1 km/s use different services and come from phases of one partial orbit.
* Eleven exclusions survive every two-gap check. Three necessarily exceed 0.1 km/s and none exceeds 1. On PSP at 05 UTC, M followed by S needs a tolerance between 0.1046 and 0.1077 km/s. The minimum excess MSE is 95.06 (km/s)².
* Among four midnight schedules with [0,1500] km/s, two of 26 pairs are excluded. One necessarily exceeds 0.1 km/s. Both can come within 1 km/s. This is a different population from the 100 primary schedules.
* The counts do not measure how often a service actually loses, how often two rules will change rank or the probability of any assigned speeds. Each panel reuses one time series. All measured winner pairs were already feasible.

## What the bounds measure

For each assignment and each fallback, subtract the smallest error among entries from the nominee's error. Use the larger deficit across the two rules. Minimize it over shared assignments, once for MSE and once for RMSE. We use fixed weights on the full schedule.

For MSE, the original optimization maximizes the smallest rival-minus-nominee gap. Its margin `gamma` therefore gives the exact minimum excess `D = max(0, −gamma)`, up to the solver bracket. This value is zero for a tie as well as a strict win. Across the 81 exclusions D ranges from 3.73 to 700.52 (km/s)² with median 262.46.

RMSE preserves individual rankings but changes the tolerance problem. At least one policy has an MSE deficit of at least D for every assignment. Suppose B bounds the RMSE of the best entry under either policy. The required RMSE tolerance is then at least `sqrt(B²+D) − B`. We bound each entry at the farther speed endpoint per missing row. For each policy we take the smallest such upper bound across entries, then take the larger bound across policies. These separate upper bounds need not hold with equality at one completion.

For an upper bound we evaluate an assignment that attains the MSE optimum. Where changing an unknown speed has zero effect on all MSE gaps, we also try the endpoint with larger total squared loss across policies and entries. We use the smaller of these two achieved maximum deficits. The median minimum RMSE tolerance is bracketed by 0.329 and 0.338 km/s.

**Caution.** Raising a large common squared error can shrink an RMSE gap. For example, at the median D, achieving a gap no larger than 1 km/s under both rules requires the best RMSE under at least one rule to reach at least (262.46 − 1)/2 ≈ 130.73 km/s. This follows by expanding the square. Near-first feasibility alone says little about absolute skill. No completion is an estimate of actual missing speeds.

## Check the calculations

The full replay now includes this check. To repeat it separately, start from a completed 73- or 75-table replay with the [CPU environment](../../support/reproduce/VERIFY.md). Supply `--cache CACHE` if your input cache is separate. Use a fresh directory. The output includes both result tables and an independent numerical check.

```sh
python -B experiments/time-transfer/near_first.py --run .replay/audit --out .replay/extra-costs
```

The [runner](near_first.py) checks the earlier schedules and forecast digests. The [checker](check_near_first.py) reconstructs the forecasts and outcomes, solves a second endpoint program for MSE and directly evaluates 1,224 assignments across 612 pairs including the wider range. It checks counts, costs, ties and repeated verification keys. The local file `witnesses-local.npz` contains constructed completions at missing positions only. Keep it with your run. It is unnecessary for rerunning the procedure.

In `pairs.csv`, `mse_cost` and `mse_cost_upper` describe the lower and upper numerical certificates for D. The `rmse_lower` and `rmse_upper` columns bracket the distinct minimum RMSE deficit. The summary counts a case above a tolerance if its lower bound exceeds the tolerance plus 10⁻⁷ km/s. It counts it within if its upper bound is no larger than the tolerance minus 10⁻⁷. Other cases are open. The groups for the same nominee, different nominees and higher-order exclusions overlap with the mission breakdown.
