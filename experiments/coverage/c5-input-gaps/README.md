# D3 input gaps

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This experiment tests D3 (Cross-Spacecraft Wind Forecasting). Use the public fixed kit and its reconstructed output folder. PLOT_PYTHON is the interpreter from the release plotting environment. The script checks the registered hashes and reproduces the full and complete-window orbit-weighted scores before evaluating randomized masks.

    PLOT_PYTHON -B evaluate.py --kit KIT --run REPLAY --out new_result.json

Both wind speed methods supply all 711 input-eligible forecasts. Under the retrospective alternative, a forecast is issued only when all 24 allowed input bins are present. Evaluate these genuine measurement gaps using the original predictions. Draw all simulated masks on the eligible roster before consulting future label availability.

|Target spacecraft|Eligible, verified|Issued under strict rule, verified|AR RMSE shift|Chronos-2 RMSE shift|Shift in their matched difference|
|---|---:|---:|---:|---:|---:|
|Solar Orbiter|443, 381|363, 304|−4.279 [−8.804, −0.727]|−6.080 [−11.785, −1.339]|−1.801 [−3.455, −0.222]|
|PSP|268, 224|209, 180|−3.805 [−17.967, 3.971]|−3.331 [−14.224, 3.700]|+0.473 [−2.029, 3.964]|

Units are km/s. Shifts measure the retained minus full orbit-weighted RMSE or model contrast. Brackets give pointwise paired orbit-bootstrap intervals. Both models use the target spacecraft's own past and retain their original source-trained or zero-shot adaptation.

On Solar Orbiter the full Chronos-2-minus-AR difference of +6.354 km/s falls to +4.553 under strict issuance. Each leave-one-orbit-out analysis produces a negative change (−2.452 to −1.306). Uniform random masks of the same size change the contrast by +0.030 on average, with central 95% of draws [−2.169, 2.311]. Matching orbit and speed yields +0.120 [−1.941, 2.220]. This randomization range includes the observed change. On PSP the difference is +11.454 on the full cohort and +11.927 under strict issuance. The conditional random means are +0.012 (uniform) and +0.462 (orbit and speed). The rank between the two models is unchanged in both empirical subsets.

Within-orbit speed conditioning permits exchanges in 17 of 18 occupied cells on Solar Orbiter and 20 of 29 on PSP. The scored set retains all six and eleven respective orbits under observed strict issuance. Across 32,000 simulated masks, six PSP within-orbit draws have only ten represented orbits, evaluated with the original metric for represented orbits. Uniform and orbit-by-speed draws always retain all orbits in both directions. With six Solar Orbiter test orbits, the effect remains conditional on these historical trajectories. Model errors on complete and incomplete windows are verifiable for some issues only.
