# Input selection, issuance and verification across the fixed calendars

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This is a retrospective synthesis. The original audit outcomes, D1 and D3 selection contrasts and individual D2 stratum scores were known. Fix the following before computing new D2 contrasts, resampling them or unifying the loss accounting. Reuse only archived data frozen at 2026-12-12 15:28:13 UTC. Use the original models, cutoffs, observation masks and predictions. Do not pool quantities across tasks or transfer directions.

## Population

Use the D1 48-hour cadence (692 Wind issues, +72 h), D2 three-hour cadence (8,760 Dst issues, +24 h), and D3 daily geometry-based calendars (522 Solar Orbiter and 818 PSP issues, +24 h). On these calendars an input gate retains all complete histories for D1 and D2 and the original latest-value and 6/24-hour coverage rule for D3. Thus the retained D1 population is 500, including nine missing targets. Excluded means rejected by the input gate within the scheduled domain. Report the observed and unknown cells on each side of the gate.

## Difficulty on observed targets

Measure the same reference's RMSE on excluded and retained cases, and subtract retained from excluded. Positive means higher error on the excluded measured cases for this reference. The D1 reference is the corresponding training fold's target mean. D2 uses the previously fixed persistence forecast Dst(t−2 h), available everywhere. D3 uses 400 km/s on the shared orbits. Use the original task weights. Additionally evaluate a zero Dst constant as an exploratory input-independent check. Re-evaluate both D2 references without hours tagged to the May 2024 episode beginning 2024-05-10 19 UTC, retaining the original calendar axis for resampling. Report D2 year-specific gaps as diagnostics.

## Policy contrast and accounting

Use the original paired contrasts. The expanded arm fills missing D1 test features with training means, allows native D2 missing-value routing, or issues D3 one-lag AR whenever the latest point exists. The strict arm issues the identical prediction only on gate-retained cases. Compare first on common, verified issues. Then replace missing predictions on each side with the same task fallback (D1 latest field then training target mean, D2 persistence, D3 fixed 400). D1 also uses the existing field-only Ridge fallback sensitivity. Never fill verification targets.

Each observed issue has score weight w, uniform by issue for D1 and D2 and equal by observed orbit then by observed day within orbit for D3. Evaluate expanded minus strict squared loss. The sum of weighted contributions on the newly served observed cases must equal the measured policy MSE gap. Report the mass of these cases and their internally normalized weighted loss gap. In D3 keep the original full-calendar orbit weights when decomposing the gap, since not every excluded day has a usable latest speed. Also count differing forecasts without a verifying observation. Report D3 conditional full-calendar MSE gap bounds using the same unknown speed in [125,1000] km/s per issue on the two sides and full-calendar orbit weights. Do not bound Wind targets by assumed maxima.

## Sampling

For paired 95% intervals use the 2.5th and 97.5th percentiles of the within-draw RMSE difference. Carry the complete masks through each draw. D1 has 2,000 year-stratified 27-day calendar-block replicates. D2 has 4,000 circular 28-day moving-block replicates within issue years, truncating the final block. Both use NumPy PCG64 seed 314159. D3 has 10,000 equally weighted paired target-orbit replicates with seed 20261212. Suppress intervals with fewer than two contributing groups on either side or less than 95% valid draws. These are pointwise historical diagnostics. Difficulty is reference-dependent, uncertainty from sampling differs from uncertainty due to unknown outcomes, and observational selection differences need not be causal.
