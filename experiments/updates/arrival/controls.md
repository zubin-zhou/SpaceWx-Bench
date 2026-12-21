# Can generic smoothing account for the radio result?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Secondary comparison. We have seen the [delay study](protocol.md), its pointwise intervals and its additional simultaneous check. In particular we know the halfway rule improves on carrying the observation forward at 69 h in both periods. This could be a benefit of shrinking extreme observations. This check does not create new holdout years.

Freeze the following before evaluating these controls. Use only the existing RSGA menus at zero additional delay under the same source cutoff. A decision has three horizons to nominal measurement. Let x be the observation in today's available report, f the prediction in that report. The candidate is (x+f)/2. Keep every scheduled date. The two services make identical decisions when no eligible current pair exists. Never fill history with subsequently released reports. From each earlier decision use only the observation it already had in an eligible RSGA. Use only dates strictly before the current origin, never previous verification labels. Report missing histories and retain cold starts. Only use history represented in the three sealed menus, deduplicated by origin.

Compare the candidate to the following controls under MAE.

* The current observation x and the printed forecast f.
* The mean of eligible observations in the last seven calendar days including today, the corresponding 27-day mean, and halfway from x toward each mean. Require at least two observations for each mean, else use x.
* The reading exactly 27 calendar days before the target, or x if missing. Also evaluate halfway from x to this solar rotation control.
* An observation-only extrapolation halfway from x to a forecast that repeats the change over the previous h calendar days, where h is the number of days from the origin date to target date. If that earlier observation is missing use x.

Write a sealed menu before accessing DSD. Dates before the first permitted origin are missing. A missing current pair has zero contrast. No optimization. Report 21, 45, 69 hours separately on the 1,096 days of 2023–25, the 273-day 2026 prefix and each full year. Verify the contrast to x against the previous experiment. Use paired bootstraps, 10,000 draws with seed 141462, 28 and 56 days separately. Resample contiguous calendar blocks within year. Couple all products by date. Keep the shorter final blocks. Report pointwise percentiles and a centered maximum standardized deviation across all 54 pooled-period and prefix contrasts, separately for each block size. Report the three single years descriptively. Mark exceptions and retain ties.

These finite controls can test specific explanations. They cannot show that a forecast adds information conditional on every possible transformation of the observations. Timing ranges from the first analysis concern its own comparisons only.
