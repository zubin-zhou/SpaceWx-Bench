# Sensitivity to the collection window and changing issue times

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This extension follows the initial main and additional-observation scores. The [observation procedure](https://doi.org/10.1002/swe.20064) and a [recent account of the sampling and filtering](https://doi.org/10.1029/2025EA004854) describe a one-hour collection period, with the reported timestamp at its midpoint. Measurements within the hour can be interleaved with background checks. The nominal 20 UTC target need not be an instantaneous sample or a simple hourly mean. The original six decisions and their results stand. Here we vary the decision time. Use the same locked copies and DSD verification. No revised outcomes or retrospective issue reassignment.

We have inspected the six endpoint scores, release counts and particular large changes. We found seven report records across archives between 19:30 and 20 UTC and no RSGA measurement used on its day before 22 UTC. The observed 343 sfu on 17 February 2023 was influential. The D5 catalog contains a GOES X2.2 peak at 20:16 that day. We have not computed the full curves, the shifted fits or the flare-stratified scores. These are prompted checks. They are not independent confirmations.

## Earlier decision

For a full nominal 24, 48 or 72 hours before the **beginning** of a 19:30–20:30 UTC collection window, use 19:30 UTC on the corresponding decision date. In this variant only, the target key is the nominal window start. Keep date and daily verification fixed. Reconstruct all route choices, observation ages and numerical features with the shifted deadline. Repeat the 24 annual training problems with the same feature groups, cutoff, algorithms, seeds and hyperparameters. Seal all 8 columns before scoring this run. Expose both sets of inputs and check the differences. Keep all dates and report changes in direct coverage and issued rules as well as model scores. Each study serves its own deadline. Never post the later view's prediction at the earlier time.

## Variation within the evening

For 2023–25, individual years and January–September 2026, evaluate every minute boundary from **19:30 through 23:59 UTC**, 270 decisions on each of the three decision dates. The dates are one, two or three calendar days before target noon. Maintain the full calendar. Apply the existing timing rules on both recorded clocks. At each minute compare three MAE differences, all on the same dates.

1. Combined rule minus DAYIND persistence.
2. Combined rule minus persistence also using RSGA observations under [the later information set](information.md).
3. RSGA forecast with that updated persistence as backup, minus that updated persistence.

Record how often each product can issue, the source of the combined prediction and the number of same-day observations. The first comparison represents a user without the additional observation feed. For this analysis expressly require that both RSGA clocks be at or beyond 20:30 UTC on the observation date. Flag any change from the two previously locked endpoints. Never assume a correction is known before its own clock. Do not evaluate learned predictions at intermediate minutes.

Use the same within-year block draws for the entire set of 3 × 3 × 270 differences, paired by target day. For each era and year report the 95th percentile of the **maximum absolute deviation from the observed mean** over the entire set for each bootstrap draw. Center a simultaneous sensitivity band of this half-width at each sample mean. Include 28-day blocks and the focal 56-day check. Keep all minutes. Report the unweighted minute average only as a descriptive summary of these decision times. Dependence, discrete clocks and conditional resampling limit interpretation. Do not select or recommend an optimal minute.

## Coincident X-ray peaks

Use the locked [D5 GOES peaks](../flare/data/peaks.csv) only as an after-scoring diagnostic. Flag a date if a catalogued XRS-B peak of at least 10⁻⁵ W/m² (M1+) falls in [19:30,20:30) UTC. Repeat at 10⁻⁴ W/m² (X1+). Tabulate events and days. For all six original fixed decisions show paired losses with and without a coincident peak on the target date, the original observation date, the updated observation date, and the union. Preserve unobservable dates (e.g. a 2022 input before the D5 catalog) as a separate stratum. Include both the original and updated baselines, the combined forecast, and RSGA with updated fallback. Use no flag to select, correct, filter or retime a prediction. A temporal coincidence does not identify the contribution of a burst to the radio flux measurement. The DSD target remains the reported observation.
