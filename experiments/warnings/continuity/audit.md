# Offline sufficient statistics

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This file specifies the reporting format after the policy coefficients were sealed and before computing their test comparisons. Raw provider observations remain outside the release. The annual folds, method columns and protocols stay fixed. The later products are usable only with the release evidence required by protocol.md.

For each aligned issue, b is the service using its immediate fallback on a strict abstention. Let e = b − y. The differences a and m are the aligned old prediction minus b and the old training mean minus b. Set both differences to zero when the strict service issues or no older prediction is available. Each coefficient pair u,v produces a service with error e + u a + v m. Six sums suffice for any such rule that is constant within the block.

| Column | Sum |
|---|---|
| s0 | e² |
| ga | e a |
| gm | e m |
| aa | a² |
| am | a m |
| mm | m² |

The validation prefix is identified by release times. Split each 28-day block only where needed to expose the December 5 cutoff. To audit a given year's coefficients take the four earlier whole years and only trainable=1 in the fifth, most recent year. Check that the gradient's inner product with every direction from the chosen weights to a vertex is nonnegative. By convexity this proves there is no improving feasible direction. A separate checker uses source-level data to verify all six sums and the training-row identities. Rejoin split blocks before computing intervals. The first five years have no adaptive decisions. Report them for all individual leads and the fixed rules.

In addition to the prespecified central comparison, report the two-input rule against each fixed rule and the aligned-only rule. Report each single-input rule, full substitution and each half mixture against the immediate service and compare each aligned control with its shrinkage control. Include deletion of each year. Keep all individual years as well as pooled periods. The pooled 1980–2025 comparison begins when adaptive rules are available. Report the shorter 2026 panel on its own if available. Provide absolute pooled scores, their denominator, the number of changes possible and the number of blocks with nonidentical loss sums. The year-resampling interval is omitted for fewer than two affected years. Descriptive intervals condition on coefficients and models, with no post-hoc policy search.

An optional submission provides a single **annual** pair per task and fallback. The two weights must be nonnegative and sum to at most one. An omitted choice retains the immediate service. Scores use the entire schedule. State the last training release used, or mark the rule fixed. No extrapolation from aggregates to an input-dependent gate is admissible. Published label-dependent aggregates permit hindsight. A timestamp field can test chronology of the declaration but cannot certify blind development.
