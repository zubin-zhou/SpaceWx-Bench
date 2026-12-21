# Transfer of four archived forecast submissions

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Historical sensitivity analysis, 13 December 2026. The data vintage remains 12 December 2026 15:28:13 UTC. Earlier scores, including D2's persistence comparison, are known. This is an accounting check on the same period, with no new training or independent holdout.

Use both archived Surya plus scalar Ridge readouts and Chronos-2 for each target spacecraft in v1.1.0. Compare against the reconstructed Ridge96, tree and source AR references respectively. Keep each forecast on its original UTC issue and target pair. Restrict both submitted methods to the original roster, including the original 491-case D1 selection. The current D1 batch may differ by less than 1e-12 nT from that replay. Do not adjust any predictions. Reconcile every original paired RMSE and difference to absolute tolerance 1e-10.

Report separately the original roster, its archived predictions, any original cases with no archived prediction, and new calendar cases outside the old evaluation. On the latter cases neither method is attempted here. A missing prediction inside the old roster is an absence in the archive. Attempt logs would be needed to infer a computation failure.

Estimate A minus B RMSE on paired measured predictions and on all measured dates under shared fallback. A is the archived model and B the reference. The fallback is persistence for D1 (fold training mean when unavailable) and D2, or 400 km/s for D3. Also score the same fallback on the original measured roster to separate changing the roster from changing the fallback. On new dates both methods use the same fallback. Weight D1 and D2 by issue, D3 by orbit with equal weight for measured dates within orbit. No pooled score. Retain paired sampling intervals from the calendar scorer. Also retain the D3 full-calendar MSE bounds from that scorer under shared unknown truth in [125, 1000] km/s. Never impute verification.
