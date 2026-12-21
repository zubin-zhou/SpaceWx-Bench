# Does training on incomplete histories change the value of serving them?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This is a secondary study of the [existing test calendars](../../support/reproduce/CALENDAR.md). We know their outcomes, the published service scores and the counts below. We have not fitted or scored the additional training policies at the time of this design. The experiment adds no evaluation year or external test. All underlying product identities and the archival cutoff of 2026-12-12 15:28:13 UTC remain unchanged. These are retrospective clocks.

The released control fixes a fit learned on the original training rows. It varies the issuance rule at evaluation. We now vary training support while holding the algorithm, test inputs, issuance masks, fallback values and evaluation weights fixed.

## Training sets

Start from the [registered folds](../../support/reproduce/prepare_folds.py) and keep every training case. Earlier training sample counts below refer to overlapping fits. No test outcome enters its own fit.

* **Wind and Dst.** Keep the two historical training segments separate. Span the first and last registered issues through 2019. Start again at the first registered issue from 2022 onward. Require issue + 75 h strictly before 5 December 00 UTC of the year before testing. This conservative buffer honors the legacy longest lead. No reinstatement of the 2020–21 validation gap, adjacent buffers or earlier years. Wind uses the original 48-hour phase. Dst training is hourly even though testing is every three hours. Use lags 25 through 2 hours. Add only unregistered rows with a measured target and at least one missing input. A separate sensitivity omits additions later than the last original training issue of that fold.
* **Transfer.** Keep whole source orbits, the original distance filter, midnight clock and 1 January 2023 split. Add source dates with known target and known latest speed which fail the recent-history count test. The training set uses no labels from the target spacecraft. No additional source orbit is represented.
* Reconstruct the frozen training arrays before treating a fold as valid. On Wind and Dst require the registered set to equal all complete histories with a valid target on these candidate clocks. On D3 require it to equal the primary strict gate with a valid target.

| Training source | Test fold(s) | Registered | Additional | After last original issue |
| --- | --- | ---: | ---: | ---: |
| Wind | 2023 / 2024 / 2025 / 2026 | 1,428 / 1,579 / 1,734 / 1,824 | 122 / 144 / 171 / 262 | 0 / 0 / 0 / 79 |
| Dst | 2023 / 2024 / 2025 | 73,606 / 81,653 / 89,553 | 1,840 / 2,553 / 3,437 | 5 / 0 / 0 |
| PSP | Solar Orbiter | 119 | 51 | 0 |
| Solar Orbiter | PSP | 84 | 18 | 0 |

Membership can be inspected without a new fit by running `python -B experiments/training-coverage/membership.py --run .replay/audit` after the [full replay](../../support/reproduce/VERIFY.md).

## Fixed comparisons

For each training set, **A** serves incomplete cases when allowed. **B** uses the strict input rule with the **same fit** and the original backup. Thus the two policies agree on jointly served dates. Reuse the earlier forecast files as a reference and independently refit the registered policies first. Seal all new direct forecasts and masks before computing new scores.

* Wind uses standardized Ridge with penalty 1, per-lag training means for imputation before standardizing, and 96 lagged features. Compute those means on the observed training cells of the chosen fit. A always serves. B requires completeness and falls back to persistence or the original fold's target mean if the latest field is absent.
* Dst uses the original 120 inputs, fixed histogram tree parameters and native missing-value handling. A always serves. B requires completeness and otherwise uses persistence.
* D3 uses orbit-balanced standardized one-lag autoregression with penalty 0.01. Recompute weights over represented training dates within each source orbit. A requires the latest speed. B additionally requires four recent speeds out of six and 18 out of 24. Use 400 km/s if a service abstains.

Keep the original backup predictions fixed throughout. Also report the original field-only-then-persistence backup on Wind, the original Dst-only Ridge backup on Dst and latest speed then 400 km/s on D3. The latter completes either service with the same values when neither issues. A change in training can alter both model parameters and the distribution of training cases. This design cannot isolate sample size alone.

## Outcomes and uncertainty

1. Primary per test direction, compare expanded minus registered **A service RMSE** on every measured test issue using the primary fallback. Also show the contribution of strict-pass, A-only and neither-issued issues to the change in MSE, and the two A errors within those groups when represented.
2. Report **A minus B** service RMSE with each training policy, and the paired change in this gap. Keep both fallback choices, the earlier-end sensitivity for Wind and Dst, and all four directions regardless of sign. For D3 compute the exact full-schedule A-minus-B MSE interval under [125, 1000] km/s for each fit and both fallback policies. Do not impute missing outcomes. D1 also has missing targets and its RMSE comparisons are conditional on verification.
3. D1 and D2 weight measured issues uniformly. D3 weights represented target orbits equally, then dates equally within each orbit. Use 2,000 within-year nonoverlapping 27-day block draws for Wind, 4,000 within-year circular 28-day moving-block draws for Dst and 10,000 whole-orbit draws for D3. Use common resampling indices across fits, masks, methods and fallbacks in each direction. Report paired 2.5 and 97.5 percentiles, conditional on the fits. Repeat point estimates leaving out each test year or target orbit and, for Dst, the previously defined May 2024 episode. These are descriptive sensitivities with dependent observations and multiple contrasts.
4. The main calendars, original training contract and model-selection experiments remain unchanged. No ranking across tasks and no promotion of a winning fit to the default.
