# Real and simulated gaps in historical forecast coverage

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Fixed before the new mask simulations on 12 December 2026. AlphaSolar-Bench fixed and its published candidate results for the observed mask were already known when this follow-up was designed. All choices below use existing observations, with no fitted model or hyperparameter search.

## Scope and estimand

Use every public C1 and C2 origin from the release. Surya coverage is the presence of the registered frozen Surya plus scalar forecast, including the limitations of its input pipeline. The real mask is identical for all other methods within a task. Test all three non-Surya forecast arms that have complete predictions together with the registered scalar anchor. No prediction is generated for unavailable Surya inputs.

For any kept set S, the signed coverage effect is RMSE(anchor, S) minus RMSE(anchor, all) in nT. This equals the difference between the model-versus-full-anchor contrast and the same-model-versus-matched-anchor contrast on S. A negative value makes the first contrast look more favorable for the submitted model. Also report each complete method's coverage effect, matched contrast with the anchor, full and subset ranks and the fraction of randomized masks on which each model ranks first. Compare Surya with the anchor only under its real mask. The frozen public cohorts have 491 and 8,055 issues. Forecast support is 346 and 6,058 for Surya.

## Equal-size masks

Each draw samples without replacement from all eligible origins, including those where real Surya forecasts exist. Compare four randomization schemes against the observed mask. Use 4,000 draws per scheme and task, using NumPy PCG64, seed 20261212 plus 100 times task index (1 or 2) plus scheme index (1 to 4).

1. Uniform sampling with the real total number kept. This describes unstructured missingness of the same size.
2. Within issue year, keep the exact real count in each year. This isolates changes in year composition.
3. Within the joint stratum of issue year, registered speed bin and a binary measure of activity from the most recent permitted hour, keep the exact real count. C1 uses the Wind magnetic Bz input at t−2 hours with a cutoff at −5 nT. C2 uses OMNI2 Dst at t−2 hours with a cutoff at −50 nT. These fixed thresholds describe stronger southward field and disturbed geomagnetic background respectively. Validate the source bytes, field availability and lag clock. The historical one-hour input availability proxy remains in force. Report cell sizes and cells lacking a within-cell alternative. If a background value is absent, retain a labelled missing cell. Outcome-time storm classifications and future targets are excluded from mask design.
4. Circularly shift the real binary mask by a uniform integer offset on the ordered eligible origins inside each issue year. Each shift preserves the number selected and the runs of the ordered mask on the ring. Uneven time gaps can change their elapsed duration. This assesses sensitivity to clustered missingness.

Summarize draws with their mean and central 95% randomization range. Also record the observed coverage effect's position relative to the simulated distribution. These are finite-roster conditional descriptions. Their spread describes variation across masks. It does not estimate sampling uncertainty in the observed scientific result.

## Time dependence and checks

For the observed effect, reuse the release's paired time sampling. Resample full and selected squared errors jointly, recomputing denominators each time. C1 uses the 27-day calendar-block interval (2,000 draws) and C2 the 28-day moving calendar-block interval (4,000 draws). Report a leave-one-issue-year-out sensitivity and the paired interval for the observed Surya contrast. Report how many years contain real forecasts. Intervals are pointwise and do not establish that observations missing from Surya would have produced comparable model errors.

Verify the base ZIP and forecasts, labels, anchors, real support, cell counts, random mask size and source timestamps. Cross-check full and real Surya errors against the accepted release table. Re-run from a new output directory and compare numeric outputs. Source data and raw reconstructed labels remain external.
