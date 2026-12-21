# Does the old prediction help in a mixture?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Follow-up after observing all rolling D2 replacement comparisons. This is an analysis of the same archived forecasts, with no new training, model selection or holdout. Fix before calculating mixture effects. Keep every era, target and fallback from the rolling study, including the weak ones. The focus is Dst with native routing in 2023–25. This reference uses the same fitted tree as the strict model and is allowed to see the available cells of an incomplete input history.

Reuse the common three-slot calendar. Keep the current strict forecast when available. When it fails use the newest available older strict prediction for that target, at 48 h or else 72 h, as a candidate for mixing with the current fallback. If neither issued use the current fallback. Change no other forecasts. Compare these three candidate values on exactly the same rows.

- Aligned. Use the earlier forecast for this target, preserving fit, lead and inputs.
- Mean. Instead insert the constant computed from the entire original training sample at that earlier issue and lead. This is a control for shrinkage toward an older training mean.
- Shifted. Use the same older issue's strict prediction with lead shorter by 24 h. That targets the preceding day, using inputs of the same age, the same gate and the same forecast family but a different lead-specific fit. No observation at that target enters the mixture. This control is diagnostic. It does not uniquely identify the effect of matching the valid time.

At weight one half compare the aligned mixture with the immediate service, the mean mixture and the shifted mixture. Include each control versus immediate and full replacements as well. Score RMSE for Dst and Kp and Brier for disturbed entries. Publish full-schedule numerators, support, changes by older lead and losses by issue year. Preserve the paired rolling design, newest issue blocks of 28 days from Jan 1 within year, whole years and leave-one-year-out, seed 140727, 10,000 draws. Intervals describe archive sensitivity conditional on these fits. No repeated-test claims.

For any common scalar weight w between zero and one define D as the change in squared loss of full replacement and Q as the mean squared discrepancy between the candidate and immediate service, both normalized on the entire aligned panel (zero off the gate). The change at w is w times (D minus (1 minus w) times Q). Compare two mixtures by subtracting their coefficients. Preserve both endpoints of the affine factor, including the limit at zero. A sign on both endpoints gives a sign for all positive weights. Report paired uncertainty on these factors, including simultaneous endpoint envelopes from the same block draws. Do not estimate an optimal weight on these labels. The result does not extend to adaptive weights, other losses, or truly real-time inputs.
