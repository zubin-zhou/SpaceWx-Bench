# D3 missing verification

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

In D3 (Cross-Spacecraft Wind Forecasting), both spacecraft cohorts have forecasts for every eligible issue. Solar Orbiter has measured radial wind speeds for 381 of 443 issues, and PSP for 224 of 268. This companion asks how different the forecast errors on the remaining 62 and 44 issues would have to be to reverse the observed ordering of source-trained autoregression (AR) and Chronos-2. The [protocol](protocol.md) fixes the ranges, weights and contrasts.

| Target | Verified-only RMSE, AR / Chronos-2 (km/s) | Mean Chronos-2 MSE advantage required on missing issues to tie AR ((km/s)²) | Source training range (km/s) | Full-cohort MSE difference under that range ((km/s)²) |
|---|---:|---:|---:|---:|
| Solar Orbiter | 95.25 / 101.60 | 7,657.22 | 244.7–602.1 | +53.61 to +3,284.93 |
| PSP | 80.49 / 91.95 | 9,467.17 | 257.2–633.1 | +388.28 to +3,805.56 |

A positive full-cohort MSE difference favors AR. Within each source training range, every compatible configuration of unknown speeds preserves the lower AR RMSE. The result also holds under the narrower source 1st-to-99th percentile assumption. An applicability check found 39 of 381 observed Solar Orbiter targets and 6 of 224 observed PSP targets already outside the corresponding source training range. This counts recorded observations after fixing the ranges.

Under the wider 125–1,000 km/s measurement acceptance range in the registered protocol, the full-cohort MSE difference spans −3,065.94 to +4,845.10 for Solar Orbiter and −1,737.73 to +6,216.83 for PSP, allowing either ordering. With one orbit omitted at a time, the source training range still preserves the AR ordering in 5 of 6 Solar Orbiter cases and all 11 PSP cases. Omitting the Solar Orbiter orbit with perihelion on 2025-09-16 gives bounds of −277.33 to +2,911.20 (km/s)². These ranges are deterministic sensitivity bounds. They do not give the probability of a reversal.

## Reproduce offline

Use Python 3.9 or later with the standard library. Use the retained directories from a completed fixed replay. KIT is the extracted core containing c5/. REPLAY contains c5/base/daily_roster.csv and c5/frozen/chronos2.csv. C5_DATA is the retained c5_downloads directory containing the source mission's annual COHO ASCII files; no network access is used. Run from this directory with a new output path.

    python -B analyze.py --kit KIT --replay REPLAY --c5-data C5_DATA --out new-result

The script verifies the frozen code, rosters, orbits and predictions, checks the source-file bytes, extracts just the registered 119 PSP or 84 Solar Orbiter training targets and reproduces the original verified-only scores. Compare new-result/result.json and new-result/summary.csv with the released full calculation and two-row summary. The JSON includes each input SHA-256, date cutoff, missing weight, and leave-one-orbit results.

Within orbit g, each full-cohort issue has weight 1/(number of eligible orbits × number of eligible issues in g). The timing and missing flags come directly from the historical roster. The difference of squared errors is affine in the unknown target speed, so its minimum and maximum over each assumed range occur at its endpoints. These extrema determine sharp ranking bounds without assigning any missing speed. All 106 unavailable targets remain unmeasured. The analysis changes neither the published forecast table nor the observed-only RMSE.
