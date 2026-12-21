# Stress checks after the first joint results

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Exploratory follow-up, 15 December 2026. The design, data, clocks, eligible rows and locks in design.md remain unchanged. No new observations or recalibration of published ridge predictions. This note is frozen after observing the main results and before evaluating the checks below.

## How demanding is the definition of reversal?

At 3,542 seconds, 230 reports can reverse all ten nominal incremental comparisons together. Some differences under the cost-minimizing example are only thousandths of a solar flux unit. No single contiguous episode works. Each of the 24 separate verification sensitivities preserves the nominal sign. Check whether the joint result depends on ignoring the size of a reversal, on free choice of dates, or on a fixed verifier. Do not use verification to select inputs or to issue a prediction.

* For all ten at 3,542 seconds require each MAE difference to exceed 0.05 and then 0.10 sfu strictly, instead of just crossing zero. These round values probe the scale, with no utility interpretation. Recheck minimum late reports by integer certificates.
* Require all ten strict sign reversals at 3,542 seconds under at most two disjoint uninterrupted delays covering every susceptible decision in each interval. Enumerate or certify the shortest total duration in calendar days, including dates without a report. Charge no extra time for the gap. Give one witness, including its count of affected releases. This measures the effect of the shape of a delay pattern. None of these scenarios estimates a delivery distribution.
* At that cap all report losses for the ten comparisons either retain their original predictions or contribute zero. Verify this. Vary the post-seal verifier as in design.md, selecting one recorded field for each target shared across comparisons. For **every** field assignment, find a single delay pattern sufficient for reversal and prove the minimum cost of such a robust pattern. In the other direction bound the cost if both the field assignment and the pattern favor reversal. Allow per-comparison field choices for a relaxation giving a lower bound. Supply a genuinely common assignment for the upper bound, using at least the verified DSD result. Coexisting choices must never be inferred from separately optimized endpoints.

## How much of the adaptive result is due to conditioning?

The direction split improves on the global online blend at 45 h but does not establish superiority over the fixed half-trend or the translated ridge with the new forecast. At 21 h and 45 h the observed rule always follows the forecast in agreement cases. At all leads the matched change of feedback field leaves the chosen quarter weights unchanged. The following controls probe split choice, value of the numerical step, and whether the coarse grid masked verification differences.

Use exactly the earlier forecast and feedback cutoffs, calendars and fallback. Keep the online history and quarter grid unless specified. With a zero split variable or an empty matching history fall back to the corresponding global blend, using the global forecast weight for a forecast blend and the global trend weight for a trend blend. For trend actions a missing lag gives zero change.

* Split a forecast blend on just the sign of the forecast change (F) or just the sign of the lagged change (X). Each has the same two nonzero groups as D. Compare D minus F and D minus X. Report the contribution to D minus C in agreement, opposition, and remaining cases. Use the full denominator.
* Substitute the recent observed change for the forecast change in the blend, learning its weight either globally (T) or by the original agreement split (U). U sees the sign of the issued change, not its amplitude in the blend. Compare U minus T, D minus U and D minus T. These are comparisons of restricted actions. They cannot establish information conditional on all possible uses of the history.
* Replace the grid for C, D, Am and Bm by continuous absolute-error minimization on [0,1] using exact rational weighted medians of the residual-to-step ratio, weighted by the absolute step. Choose the minimizer closest to one half. Use suffix r for this version. Compare Dr minus Cr, Dr minus D, Cr minus C, Bmr minus Amr, and Dr minus each of the midpoint, the original half-trend and G with the forecast.

Freeze forecasts before verification. Score all 12 new differences per lead plus the original 15 per lead in a single expanded family (81). Use the identical seed, blocks, two widths, two alignments, years and deletion checks. Retain the original 45-comparison results separately. Report even exact ties and unfavorable comparisons. Conditional sampling bands cannot compensate for the choice of questions after seeing the original results.
