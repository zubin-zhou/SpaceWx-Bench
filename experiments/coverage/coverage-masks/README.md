# Historical forecast gaps in SpaceWx-Bench

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This experiment uses the fixed kit for D1 (Solar Wind Magnetic Field Forecasting) and D2 (Geomagnetic Index Forecasting). Run the unified source replay first, retaining the reconstructed references, issued forecasts and exact public downloads. The source ZIP and frozen model outputs are documented in the parent release.

    C1_PYTHON -B compare.py --kit KIT --run REPLAY --source-r2 R2_EXACT --out mask_run
    PLOT_PYTHON -B plot.py --report mask_run/mask_report.json --out mask_effects.pdf

Use the Python 3.9 environment installed with the release's r2/requirements-c1.txt. PLOT_PYTHON uses r2/requirements-figure.txt. KIT points to the unpacked benchmark. REPLAY points to the output of benchmark.py reproduce. R2_EXACT is the root of the exact-source downloads with wind/ and omni/ subdirectories. mask_run must be a new directory. The scoring script validates the kit, reference values, forecast hashes, lag clocks, speed groups and source bytes. It computes 4,000 masks per task and scheme using a fixed generator and verifies registered full and observed-pair scores. Public data and model attribution accompany the fixed kit. This supplement contains aggregate statistics and source SHA-256 values.

## Measures

Each task uses the frozen Surya issue roster as the empirical coverage mask. The complete forecasts include the registered scalar anchor and three alternative models. The script computes how the RMSE of each fixed predictor changes across retained sample sets. The observed Surya contrast uses exclusively issued Surya predictions.

- mask_report.json contains joint stratum counts, source version hashes, all models' observed estimates, year omissions, conditional means and quantiles, rank frequencies and time-block intervals.
- mask_results.csv contains the same estimands for all four complete models and five masks on each task. The observed row's low/high are a 95% time-block bootstrap interval. For random schemes low/high are the central 95% of draws given this historical roster.
- mask_effects.pdf plots the two anchors' observed and simulated coverage effects on the same nT scale.

## Findings

Surya kept 346/491 origins on D1 and 6,058/8,055 on D2. The anchor coverage effect is the RMSE on retained issues minus its RMSE on the full public roster.

|Mask|D1 Wind Ridge (nT)|D2 Dst tree (nT)|
|---|---:|---:|
|Observed mask, point and time-block interval|−0.688 [−1.972, 0.205]|+0.425 [−1.150, 1.705]|
|Uniform random, mean and central range|−0.030 [−1.061, 0.529]|−0.003 [−0.749, 0.629]|
|Same years|−0.607 [−0.723, −0.495]|+0.652 [0.418, 0.946]|
|Same years, wind-speed bin and measured activity|−0.594 [−0.707, −0.486]|+0.684 [0.442, 0.969]|
|Within-year circular shifts|−0.606 [−0.741, −0.474]|+0.650 [0.272, 1.246]|

The year controls reproduce much of the observed D1 point shift. The observed mask retained all 308 eligible D1 origins in 2023–2024, 38/76 in 2025 and 0/107 in 2026. Removing 2026 from both cohorts reduces the observed shift to −0.108 nT. The all-roster Wind Ridge score was 4.671 nT and its retained score was 3.984 nT. Comparing the Surya forecast to the former gives a difference of −0.634 nT, while the matched difference is +0.054 nT [−0.119, 0.224].

The D2 tree scores 20.333 nT on all origins and 20.758 nT on retained origins. Surya’s matched contrast is +0.503 [0.183, 0.874] nT. All D2 forecast gaps occur in 2025 (723/2,720 origins kept in that year). Among the 4,000 independently sampled activity-matched masks, 1.4% produce an anchor effect at or below the observed value. The fraction is 32.9% when shifting the real gap runs within each year. Gap clustering matters for the reference distribution. Both empirical anchor effects have time-block intervals crossing zero.

The D1 image model has slightly lower full-roster RMSE than the flat control (4.5344 versus 4.5355 nT). Their order reverses on the observed mask (3.8484 versus 3.8335 nT). The flat control ranks first on 44.5% of uniform draws and 99.925% of activity-matched draws. On D2 the order of the four complete models is preserved under the empirical mask. These point rankings depend on the specific methods and historical years.

Measured activity refers to Wind Bz for D1 and OMNI2 Dst for D2, both at t−2 under the historical availability proxy. Cell matching controls those variables and the issue year and speed bin. Only the 2025 roster permits within-year substitutions in either task. Forecast generation on unavailable inputs, counterfactual Surya error, active real-time availability and causality remain unidentified. Additional solar conditions can jointly change coverage and forecast difficulty.
