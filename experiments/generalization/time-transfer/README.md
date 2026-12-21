# Can a ranking survive a change of service?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Use the [CPU replay](../../support/reproduce/VERIFY.md) to generate these files under `RUN/transfer`. The original four main forecast directions stay fixed. These are sensitivity tests of D3, which forecasts the radial solar-wind speed at the target spacecraft 24 hours ahead.

* The [transfer plan](protocol.md) and [archive identities](lock.json) fix the two later tests, forecast rules and times. The six original Solar Orbiter and eleven PSP orbits were known in development.
* The [recovery design](recovery-design.md) followed the first pairwise results. The [three-service design](leaderboard-design.md) followed the pairwise and recovery results. Both reuse recorded forecasts. Their new calculations were specified before computing their endpoints.
* The public tables contain schedule keys, estimates and diagnostics. The local issuance files and observations stay with the user.

## A change of fallback can reverse the ordering

R and S use the same source autoregression. R needs only the latest eligible speed. S also needs sufficiently complete history. A missing forecast is replaced by 400 km/s under the first rule. The second uses the most recent scheduled speed (the bin starting two hours before issue), with 400 as backup. Each column below is R minus S on **measured** dates. Negative favors R.

| Target at 00 UTC | Scheduled | Measured | R only, measured | 400, km/s | Last, km/s | Ordering on the whole schedule |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Solar Orbiter, original | 522 | 419 | 15 | −1.136 | +0.788 | R then S |
| Solar Orbiter, 2026 arc | 92 | 87 | 4 | −5.386 | +1.800 | R then S |
| PSP, original | 818 | 349 | 37 | −1.498 | −1.175 | Both unresolved |
| Pioneer Venus Orbiter (PVO) | 1,823 | 799 | 256 | −5.534 | −2.640 | Both unresolved |

The last column allows every unmeasured speed to range from 125 to 1,000 km/s, shared by all service comparisons for the same target. This is an assumption. The measured and scheduled estimands differ. Uncertainty over other orbits is a separate question.

!Left, measured gaps on 24 overlapping issue schedules. Right, the feasible set of PVO gaps for the same missing speeds.

The 2026 arc is a portion of **one** orbit. The same directional reversal occurs at 11 of 24 issue hours. Five show the opposite reversal and eight favor R twice. Pooling the hourly schedule favors R twice on measured dates. No hour was selected for best performance. On the original Solar Orbiter panel, dropping 5 November 2023 or its orbit makes the full-schedule result under 400 unresolved. See `influence.csv`. The [orbit-weight sensitivity check](orbit-mix/README.md) shows how the same reversal can lose its guarantee without dropping any orbit.

The PVO data cover 1987–91, with a frozen Helios 2 fit from cycle 21 and targets from cycle 22. They use hourly speed and RTN angles to reconstruct a radial proxy. Coverage depends on when the spacecraft sampled the solar wind near Venus. Mission, instrument, time and solar activity vary together. Neither this panel nor the [Helios-only check](../../coverage/coverage-robustness/external/README.md) isolates a solar-cycle effect.

## One outcome must serve every comparison

In `scores.csv`, `control` labels R versus S and `models` labels S versus a 12-bin local median (M) requiring at least nine valid speeds. `h1` is the secondary Helios 1 fit on the same PVO targets. A and B in the figure refer to the first and second members of the control pair. Two letters in `joint.json` name the winners under the first and second fallback respectively. A marginal range containing zero need not permit every two-rule ordering.

On PVO at 00 UTC each policy separately allows either winner. Yet S cannot beat R under both rules at once. This exclusion disappears with the wider [0,1500] range and with the secondary training fit. Across 225 overlapping comparisons, sharing outcomes removes 70 strict combinations in 69 comparisons. Of those 70, 27 remain excluded even if every verification is hidden. A simple equal-weight test already excludes all 17 removed combinations for different models. The checks against independent linear programs are in `audit.json` and `recovery.json`.

In `recovery.csv` use `subset=all` to count each of 6,616 overlapping 7- and 27-day verification outages once. Only dates with known outcomes enter this diagnostic. The joint set shrinks in 296 windows. All 30 incorrect available-only winner pairs remain feasible. This test quantifies information and verifies logical consistency. It supplies no missing observations or calibration guarantee.

## Three services competing for first place

`winners.csv` compares R, S and M. `joint-winners.csv` tests which pairs of first places can both occur with one completion. At the nominal range, the 24 daily issue phases and the pooled schedule give 25 dependent schedules per panel. Four additional midnight stress tests use the wider range. Keep those rows separate.

1. Across 200 nominal single-policy schedules, pairwise screening leaves 456 contenders. All 456 can actually finish first under that one policy.
2. The two policy lists yield 586 pairs of possible winners on 100 schedules. Only 505 are feasible jointly. This removes 81 combinations across 66 schedules.
3. In 11 cases on eight PSP phases every pair of the four required inequalities is feasible but all four cannot hold. These are secondary observations on overlapping days. The first such phase, 05 UTC, permits M to be first with 400, or S with last speed, but forbids those two claims together. The least favorable of the six two-constraint margins is +235.40. The simultaneous margin is −95.06 in squared km/s.

`winner-pairs.csv` gives all six tests per excluded pair. Inequalities are ordered by policy, then by rival in R, S, M order skipping the proposed winner. `winner-margins.csv` reports the primal result and a separately checked upper bound. `winner-certificates.json` records normalized dual weights. The direct-loss check uses independent inputs and an interior-point LP. A positive strict margin must exceed 10⁻⁹ in squared units. A single feasible strict winner does not rule out a tie.

[How far from first place?](near-first.md) In a post hoc check, 77 of the 81 excluded pairs can come within 1 km/s of the best service under both rules. The other four come from one partial Solar Orbiter arc. Large common errors can make RMSE gaps small.

Worst-case regret is the largest possible excess MSE against the best entry on the same completion. Its minimizer differs from the measured winner in 81 of 200 policy schedules. This count and the 81 excluded winner combinations have different denominators. They describe distinct questions. The regret criterion is a stated conservative choice, without a claim to know the actual missing outcomes.

## Reviewing missing verifications

The [one-hour study](review/README.md) uses the same panels and forecasts. The original 6,616 two-service comparisons cover 3,308 distinct mask starts and lengths counted by panel. A single review can make both winners certain in 179 more windows using the width rule, or 196 using only the constant fallback. Neither a joint check nor any single review rules out the 30 incorrect observed-only two-service orderings. All 30 come from one Solar Orbiter arc. The [post hoc diagnostic](review/diagnostic.md) checks how many measurements would suffice in hindsight.

## Inspect or rerun

Use `python -B reproduce/check_winners_cli.py` for 48 analytic comparisons without downloading any observations. See [the three-entry interface](../../support/examples/shared-verification/README.md) to submit other methods. In a completed run the [phase and geometry figure](plot.py) can be regenerated in a separate environment with NumPy and Matplotlib.

```sh
python -B experiments/time-transfer/plot.py --study .replay/audit/transfer --cache .replay/audit/inputs/transfer --out .replay/figures/crossing
```

A [parent archive check](parent-archive/README.md) found no eligible measurement among the 52 missing dates potentially affecting the original midnight R versus S comparison. The simulated gains from revealing a measurement require an available observation.
