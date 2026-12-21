# How far are the excluded services from first place?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

## Status and question

This is a **post hoc magnitude analysis** of published scores. The forecasts, fitted rules, observations, 81 excluded pairs out of 586 candidates, 11 exclusions beyond every two-gap check, and numerical optimization margins are already public. We have discussed individual margins. We fix the interpretation, scales and checks here before computing the new summary. No new forecasts, independent tests, rankings or deployment thresholds are claimed.

A pair nominates a service for each of the two fallback rules. How close could both nominations come to first place under **one** set of missing speeds? Distinguish the cost of an inconsistent nomination from worst-case regret over completions and from the improvement of a validation strategy.

## Population

Use the existing [three-service design](leaderboard-design.md), including its original candidates and schedule weights. Keep all 24 issue phases and the pooled schedule on each of the four panels. Count candidate pairs within each schedule, without treating overlaps as independent. Use [125,1000] km/s for the primary result. Repeat the available midnight comparisons under [0,1500] km/s as a separate sensitivity. Show the breakdown by panel, by whether the same service is nominated twice, and for exclusions that pass every two-gap test. Report the PSP 05 UTC M/S case already described in the paper draft.

## Estimands

Let `R(f,i,y)` be the scheduled RMSE of entry `i` under fallback `f` with completed speeds `y`. For each fallback nominate `a(f)`. For each completion, regret is the nominated error minus the smallest error under that rule. Take the larger regret across the two rules, then minimize over shared completions. Do this separately for MSE and RMSE.

* **MSE.** With the original margin `gamma` defined using rival minus nominee, the exact minimum of the maximum excess MSE is `D = max(0, −gamma)`. Use the existing primal and dual brackets. Report distribution summaries in (km/s)². A zero includes ties.
* **RMSE lower bound.** Bound each entry's RMSE by `U(f,i)`, using known observations and the farther endpoint for each missing target. Set `B = max_f min_i U(f,i)`. Under every completion at least one policy has excess MSE at least `D`. Under that policy the best RMSE is at most `B`, so the larger excess RMSE is at least `sqrt(B² + D) − B`. Use the certified lower bound on `D`. This argument does not assert that the individual upper endpoints are jointly attainable.
* **RMSE upper bound.** Use the feasible completion from the MSE optimization. On missing targets where every required gap is constant in the verification, also try the endpoint maximizing the sum of squared errors of all entries and policies at that target. Use the smaller directly computed maximum excess RMSE of the two feasible completions. These are mathematical assignments, with no claim about the actual missing speeds. A feasible first-place pair has zero minimum regret.

Report how many excluded pairs necessarily miss first place by more than **0.1, 1 and 5 km/s** under at least one rule. Separately count pairs that can come within each tolerance and those left undecided by the bounds. These scales are illustrative. Use a 1e−7 km/s buffer for threshold decisions. Show the median and range of the MSE costs and RMSE bounds on excluded pairs. Retain null results. No statistical inference from counts of schedules or optimized completions.

## Verification

Check the original classifications, dual and primal MSE bounds, direct losses at the proposed assignments and ordered bounds. Recalculate lower bounds and direct witnesses separately. Test ties, a known conflict, a repeated target and an example where the MSE and RMSE units give different numerical tolerances. Reject mutated costs, counts and labels. Disclose any changes to this plan. This analysis uses the original schedules only and does not establish the consequences of a missed storm.
