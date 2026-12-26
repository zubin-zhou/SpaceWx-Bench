# When does the same comparison hold?

[Design](PLAN.md) · [Data card](../../docs/DATA_CARD.md) · [Two contrasts](results/contrasts.csv) · [Event records](results/events.csv) · [Radio models](results/radio.csv) · [Scalar controls](results/scalar.csv)

![Matched alert timelines and the attenuation of bulletin gains](findings.png)

## Recompute

Use fresh output directories at the project root. The first command runs offline with Python 3.11 and NumPy 2.2.6. The second adds nonlinear fits (reference nonlinear fits used Python 3.9.2, NumPy 2.0.2 and scikit-learn 1.6.1). The last command requires a full checkout with [prepared calendars](../value/README.md#which-editions-can-i-obtain) under local/D1, local/D2 and local/D3.

~~~sh
python analysis/tools/benchmark.py validate --out checks
python analysis/tools/benchmark.py validate --out extended --nonlinear
python experiments/validation/scalar.py local scalar-results
~~~

The default replays the events, recomputes the flare and ridge contrasts, reads the 11-service paired extrema and checks scalar reference scores. It also checks the metadata against the 13 folds. Fitting all nonlinear models on another numerical stack can give different results. Run radio.py separately with an output directory and --nonlinear to inspect differences. The optional draw.py uses matplotlib to regenerate the figure from public summaries. The code writes only aggregate results and derived case indicators.

## Two equally high peaks yield very different notice

R1 uses adjacent positive three-hour bins at Kp ≥ 5. The highest verified peak in the two windows was 26 thirds. Two episodes tied, so the earlier is the planned example and we show both. They need not represent independent storms. Times below are UTC.

| Onset | First matching Linear and MLP alert | Target bin | Forecast lead | Notice vs onset | Timely at 12 h |
|---|---|---|---:|---:|---|
| 12 Nov 2025 00:00 | 10 Nov 06:00 | 12 Nov 06:00 | 48 h | 42 h | Yes |
| 19 Jan 2026 18:00 | 19 Jan 15:00 | 20 Jan 15:00 | 24 h | 3 h | No |

For each of the ten episodes peaking at Kp ≥ 7, remove the newest eligible file at the 24 h onset decision and replay that single loss throughout its window. In each peak example seven calls switch input. Neither first alert changes. Across all ten, the two services each retain nine timely detections. Linear loses three hours of notice once. MLP loses three hours once and six hours once. Base uses no bulletin and detects two in time. File removal is simulated, falls back to the next eligible input or Base, and does not imply a delivery failure. [Timeline](results/timeline.csv) includes later decisions. Negative notice denotes an alert after onset. A blank in events.csv means no matching alert. False-hour changes cover the full window under each individual removal and must not be summed over cases.

## The protocol changes the comparison

With the same 11 services, two windows and 5% file budget, counting any matching timely alert resolves 28 of 110 comparisons under the default two-run constraint. Giving credit only for the onset bin resolves nine. Of those nine, five preserve an original strict direction. Allowing four runs instead resolves eight and allowing any number resolves three. Grouping after a 24-hour quiet interval resolves 55, including 24 of the original directions. This changes event identity. No original strict direction survives more than six of the twelve protocol combinations. The 15 additional directions resolved by pairing survive at most four.

[Protocol grid](results/protocols.csv) · [Individual directions](results/retention.csv) · [Calibration](results/calibration.csv)

Separate 5% thresholds at each lead give 54 strict comparisons. The joint 5% allowance gives 28. The separate rule can exceed the intended total alarm allowance. Counts of strict comparisons are not measures of forecast quality. The default controls the union of alerts and credits either lead once because the question is whether an episode is detected in time. The two-run budget tests clustered interruptions. None of these choices is an estimate of operating practice.

## Two checks for temporal dependence

We collapse three leads to one paired loss per issue date on D6 and three updates to one paired loss per target day on R2. For a subset, center the observed differences and assign zero influence to missing or out-of-subset dates without changing the denominator. Use a Bartlett-weighted covariance sum through 27 calendar lags and divide by the squared number of included days. The interval is the mean plus or minus 1.96 standard errors. Also check 7 and 54 lags. For deletion ranges, omit one occupied nonoverlapping block at a time, starting at the first included date.

| Contrast | Mean | 95% interval | Range after dropping one 27-day block |
|---|---:|---:|---:|
| D6 short minus long gain, sfu | 0.342 | [0.192, 0.492] | 0.317 to 0.368 |
| R2 MLP minus latest Brier on X1+ days | 0.144 | [0.029, 0.259] | 0.077 to 0.162 |
| R2 MLP minus latest Brier on all edited days | −0.0042 | [−0.0089, 0.0005] | −0.0063 to −0.0034 |

Only the first two contrasts receive Holm adjustment. Their approximate two-sided adjusted p-values are 0.000015 and 0.014. The outcomes were previously seen. This is a sensitivity analysis with fixed forecasts, not an independent confirmation or correction for the wider model search. The 22 positive days occupy only 12 blocks, so asymptotic evidence is limited. [Flare estimates](results/flare.csv) agree in direction with the earlier [block resampling](../resource/tests/ci.csv). The labels overlap.

## What does longer history change?

For each forecast lead, keep the same training rows, use validation MAE to select one of three settings per model and compare identical 981 complete issue dates. The gain is MAE without the forecast field minus MAE with it. Longer history adds the preceding 27 calendar days from past issued measurements. The short history uses current and prior observations.

| Predictor | Short gain | Long gain | Short minus long and pointwise 95% interval |
|---|---:|---:|---:|
| Ridge | 0.367 | 0.025 | 0.342 [0.192, 0.492] |
| Histogram boosting | 2.027 | 1.972 | 0.055 [−0.178, 0.288] |
| MLP | 0.449 | 0.139 | 0.309 [−0.058, 0.676] |
| Boosting on changes | 0.580 | 0.432 | 0.149 [−0.060, 0.357] |
| MLP on changes | 0.709 | 0.132 | 0.577 [0.280, 0.874] |

Absolute error matters. With long history and forecasts, the level-based tree model scores 24.81 sfu versus 10.11 for ridge. After seeing the large error we also predicted changes from the current flux, adding the current value back before scoring. This yields 11.37 for boosting and 10.15 for MLP. Both change models retain some long-history gain. The size of the effect depends on how the history is used.

A separate ridge check adds a single measurement dated 21, 27 or 33 days before the **target** to the short history. Without a forecast, MAE is 10.275, 10.854 and 11.321 sfu. The exploratory difference between offsets 27 and 21 is 0.579 [0.255, 0.903] sfu. These controls do not identify a unique 27-day rotation effect or an optimal lag.

[Ridge penalties, tree leaves and MLP epochs](results/radio_fit.csv) · [Paired contrasts](results/radio_checks.csv). Training uses observed values plus availability indicators, standardized on training records. The MLP averages seeds 17, 43 and 101. Code 1 in bulletin adds the forecast. No long-history outage claim is made.

## Scalar controls

The [NLinear design](https://github.com/cure-lab/LTSF-Linear) subtracts the latest value and restores it after the forecast. Here a single-output adaptation uses ridge fitting, the same target-only 24 hourly inputs, standardized missingness indicators and the same three validation penalties as the uncentered comparator. Missing last observations use the training mean. NLinear changes RMSE from 4.36 to 5.06 nT on D1 and from 23.17 to 26.14 nT on D2. D3 changes from 113.66 to 109.50 km/s toward Solar Orbiter and 93.86 to 100.32 in reverse. Six and eleven verified orbit groups limit interpretation. D3 uses the corresponding speed channel on the available spacecraft, regardless of the training direction.

The D2 physical control uses the [O'Brien and McPherron](https://doi.org/10.1029/1998JA000437) pressure correction and decay time. From the last observation two hours before issue, propagate pressure-corrected Dst for 26 hours with constant proton ram pressure and zero further injection. Restore the pressure term at the end. Its quiet-driver assumption makes this a recovery reference, not a reconstruction with future solar wind. It uses persistence when pressure inputs are missing (161 calls). RMSE is 25.50 nT versus persistence at 27.82 and full-input ridge at 22.43. These information sets differ. The [scalar intervals](results/scalar.csv) use the original date blocks or orbit resampling and compare to target-only ridge, stored as classic. [Validation choices](results/choices.csv).
