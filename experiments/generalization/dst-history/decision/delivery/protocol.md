# Can the same forecasts lead to different decisions when delivery changes?

## Scope and prior knowledge

This secondary stress test follows the [quarterly Dst analysis](../protocol.md). We know all three historical archives, forecast values, masks, scores and service choices, including the MAE study. In 1976–84 the tree missed about 75% of issues and the choice based on service loss always selected Ridge. In 1998–2009 and 2024–25 the tree missed about 8% and the observed service advantage was small or reversed. That comparison changes the epoch, training history, weather and coverage together.

We have not yet computed the additional delivery interventions below. Fix the design before doing so. The question is whether changing the delivery of one model **alone**, holding the observations, candidate forecasts and fallback fixed, can move decisions or later losses on these same dates. No part of this study supplies fresh labels, independently tests the original findings or estimates a real instrument failure distribution.

## Intervention and fixed population

* Keep the original 92 quarterly decisions, all validation and subsequent test issues, and the chronological safeguards in the linked design. The primary stress panel is **1998–2009**, the longer of the two higher-coverage panels (48 quarters). Also report 1976–84 (36 quarters) and 2024–25 (8 quarters), without removing storms, low coverage or bad choices. There are no new fits or changes to the data split.
* A complete-history tree forecast T is suppressed with additional probability p. This is a delivery failure **after** fitting and prediction. Originally missing T stays missing. The same Dst persistence fallback P at issue minus two hours fills either failure. Ridge R, its issue schedule, every input history, and every verification stay unchanged. Suppressing one delivery cannot change a later prediction.
* Use p = 0, 1/4, 1/2, 3/4 for every period. The primary contrast uses **3/4 versus 0**, chosen in advance because it brings delivery of a roughly 92%-available model near the sparse historical regime. Absolute delivered coverage is (1−p) times original coverage in expectation. Do not fit a rate to the data. This asymmetric intervention asks about the reliability of one service.

## Analytic experiment with a known outage rate

Let B be T with P on the original gaps. For each scheduled issue, the expected squared loss of that service under the added failures is

```text
(1−p) (B−y)^2 + p (P−y)^2 .
```

This is an average of losses, not the loss of an averaged prediction. Assume the same rate on every direct tree issue, independent of all recorded data. Use expectations on both validation and deployment schedules. Do not provide the next quarter's realized errors or coverage to the selectors.

1. **Common** uses the historical mean squared error difference on direct issues. A common retention multiplier cancels in the ratio of expected loss sums to expected issue counts. This is the population criterion, not the expectation of a finite random sample ratio.
2. **Service** compares the full average validation loss above to Ridge under the declared rate. Validation covers the same 337 days ending 28 days before each quarter. As before, choose T only when its advantage exceeds 10⁻⁹ nT². Ties and unavailable direct comparisons choose R.
3. Report **unchanged Service** (original p=0 choice, deployed with added failures), **fixed R** and **fixed T**. All rules use the identical test-time intervention. A quarter-specific hindsight choice is descriptive only. With R as the fallback the expected service gap should equal the original common difference times original common coverage times (1−p), so the two selectors should agree apart from the numerical tie rule.

**Primary outcome.** On the 1998–2009 issues compute G(p), root of pooled expected Service MSE minus root of pooled expected Common MSE. Report G(3/4)−G(0) in nT, both levels, changes in validation choices and subsequent disagreements. A negative contrast means Service gains relative to Common under this intervention. It does not establish that either service improves in absolute terms. Also report the change versus unchanged Service at the same test rate, fixed policies, conditional wins on discordant quarters, and affected issue counts. Use pooled expected losses before taking square roots. Do not label this the expected value of sample RMSE.

For G and its paired change from p=0, keep all model fits and decisions fixed and jointly resample complete evaluation years. Follow the earlier 10,000-draw year and circular two-year procedures, NumPy default_rng seed 314159 restarted for each panel and block size. Report 2.5% and 97.5% percentiles and leave-one-year-out ranges. No interval below five years. These are conditional diagnostics with overlapping training and validation periods. No tests over a grid of rates.

## Realized schedules with the same marginal delivery rate

In a separate check, recompute both selectors on actual surviving forecasts. For periods of **4** and **28** calendar days, withhold originally available tree deliveries on the first p times period consecutive days of each cycle. Index a day by the integer UTC day of **issue** since 1970-01-01. Add each possible integer phase offset before reducing modulo the cycle length. Each phase is fixed for all validation and upcoming test dates. Evaluate every phase once at each positive rate and use the original result once at p=0. No favorable start date may be selected.

For each phase compute the same common and service validation criteria on the masked data, then deploy both with the identical mask. Record empty common sets, discordant quarters, different choices from p=0, RMSEs, fixed policies and G. For each cycle length and rate report the pooled gap across all phases (equal weight by issue and phase), minimum, median, maximum and count with negative G. Every eligible issue is removed equally often across rotations. The two cycle lengths and the analytic test therefore have identical aggregate issue exposure and fixed-service squared errors. Choices and their resulting losses need not average to the same values. Overlapping phases are not independent replications.

## Integrity and interpretation

* Read only the registered model rosters and verified replay inputs. Seal the validation choices for all schedules before computing test errors under these interventions. Verify insensitivity to changing subsequent outcomes. Independently reconstruct the phase masks, counts, choices and loss arithmetic. Compare p=0 with the original 92 dated choices and summary scores, check the Ridge fallback identity, and verify equal exposure of each fixed service over phases.
* Report all outcomes, including no difference, worse outcomes or a fixed-policy tie. Suppressing additional valid forecasts is a controlled thought experiment. Real input outages may be related to specific storms and may change what subsequent models see. There is no basis here to attribute the difference between historical periods to coverage alone. Publish only calculation summaries, choices and hashes. Keep raw observations and per-issue persistence internal.
