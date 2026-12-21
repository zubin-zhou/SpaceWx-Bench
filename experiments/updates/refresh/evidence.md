# What did a new day of observations change?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

For each target `v`, take the 48 h forecast history. At 24 h keep it and add only Dst (D), only wind (W), or both. We compare the fitted forecasts on all 147,800 common keys in 1975–2025. First minus second is reported for losses, so negative D−W favors D. All results condition on a retrospective [clock model](sources.md). Do not use them to prescribe instrument investments.

## One choice, four answers

| Tree forecast | 48 h only | Add D | Add W | Add both | 24 h only | D−W, simultaneous 95% range |
|---|---:|---:|---:|---:|---:|---:|
| Dst RMSE (nT) | 20.335 | 18.768 | 18.919 | 18.281 | 18.269 | −0.151 [−0.304, +0.001] |
| Kp RMSE | 1.345 | 1.317 | 1.282 | 1.276 | 1.276 | +0.0356 [+0.0306, +0.0406] |
| New entry Brier | .06405 | .06162 | .06081 | .05867 | .05858 | +.00081 [+.00030, +.00132] |
| Occupancy Brier | .10635 | .07630 | .08346 | .07111 | .07112 | −.00716 [−.00901, −.00532] |

The [primary Dst comparison](protocol.md) gives a 28-day paired percentile interval of [−0.260, −0.045] nT and a 56-day interval of [−0.259, −0.046]. Resampling years gives [−0.325, +0.020]. The table uses 28-day blocks with one maximum standardized deviation over the four tasks and three horizon pairs (`metrics/joint.csv`). For Dst, both the model and the sampling unit matter. Linear D−W is +0.164 nT and mean attention gives −0.040 nT. On the same 48→24 tree comparison, Dst changes to +0.476 [+0.186, +0.807] in 2023–25 (8,696 keys) and +0.175 [−0.411, +0.657] in the separate 2026 prefix (2,160 keys). Comparing only complete old and new windows on the full years also favors W, 16.320 versus 16.590 nT, sacrificing 61,895 targets. These are different populations.

For Kp, W scores better on each update pair with all three simultaneous ranges above zero. For entry at 72→48 h the difference is −0.000084 [−0.000275, +0.000107]. Lead for the two events is measured to the **end** of the 24-hour window. At the nominal 24 h decision the window opens immediately. Neither event implies 24 hours of warning.

## One threshold, different events

Of 21,727 windows with a Dst hour ≤ −50 nT, 10,210 contain an entry after 24 clear hours. In the 11,517 remaining windows, 11,156 have a disturbance in the D update. This accounting uses a history withheld from W. It cannot be used as a selection feature.

The [cross-score experiment](diagnostics.md) keeps dates fixed. The D−W Brier gap changes from +.000810 for entry to −.007161 for occupancy. The following matrix helps explain why. Rows denote the training objective and columns the outcome used for checking it.

| Tree fits | Entry label | Occupancy label |
|---|---:|---:|
| Entry | +.000810 | +.010786 |
| Occupancy | +.022970 | −.007161 |

Changing only the label has **opposite effects in the two rows**. Averaging both orders gives −.010077 for the change of label and +.002107 for the change of fits. The off-diagonal comparisons are accounting terms. No unique causal allocation follows. The direction of the diagonal comparison survives restriction to 18,475 disjoint midnight windows (+.000832 and −.006893) and averaging the two probabilities wherever an entry was given higher probability than occupancy (+.000863 and −.007165). This inconsistency occurs for 41,855 D forecasts and 32,731 W forecasts. The attention mean shows the original change of sign. Ridge gives +.002103 and +.000417 instead.

## Buying one update for all four tasks

[The dated rule](choice.md) uses prior losses and the completeness of the **old** history. At 48→24 h it changes 95,586 of 133,312 tree decision probabilities compared with pooling old statuses over 1980–2025. This is a count of affected forecasts, with 46 years of decision rules. The comparison specified for this task is status minus pooled.

| Loss | Status score | Change from pooled | 28-day interval | Resampled years |
|---|---:|---:|---:|---:|
| Dst RMSE | 18.765 | −.0223 | [−.0441, −.0009] | [−.0537, +.0016] |
| Kp RMSE | 1.2844 | −.00346 | [−.00433, −.00262] | [−.00649, −.00110] |
| Entry Brier | .06041 | −.000091 | [−.000186, +.0000003] | [−.000191, −.000017] |
| Occupancy Brier | .07667 | −.000128 | [−.000336, +.000075] | [−.000369, +.000133] |

A [follow-up criterion](frontier.md) compares the largest excess squared error over the better fixed stream, relative to the old loss for each task. Even choosing the best constant probability in hindsight (54.55% D) incurs 2.91%. The status rule averages 38.97% D and incurs 1.04%, worst on Kp. Its margin is 1.87 percentage points. Projecting the joint 12-component rectangle gives [0.65, 2.84] points with 28-day blocks and [−0.67, 4.00] with years. On the same full years the attention margin is +1.96 points and the linear margin is −0.70. Tree margins are −2.27 in 2023–25 and −1.38 in January–September 2026. The metric was introduced after inspection. A positive margin does not imply an improvement on every task.

## Artificial omissions versus a different archive

The next studies followed inspection of the preceding scores. We fixed each comparison in turn, preserving earlier outputs. Readers can inspect individual seeds, policies that revert to the old forecast and every intervention.

- [Impose gaps](diagnostics.md). Transplant only the visibility of new W inputs from 1975–96. Preserve native gaps. Seventeen of 22 donor years reverse the 2023–25 Dst ranking of the two updates under direct prediction.
- [Train with gaps](resilience.md). Randomly select half the training rows and add 1975–84 gaps. Test over 1997–2025 (84,040 outcomes), using 1985–96 masks with equal weight in the squared losses. Ordinary W gives 24.372 nT. Another model with only new presence flags gives 24.371. Training with intact patterns gives 17.782, dispersing the same columns gives 17.813, reverting on any gap gives 18.403 and choosing D gives 17.323. The intact-minus-dispersed gap is −.031 [−.054, −.008], with a year interval of [−.065, +.008]. On **unmodified** OMNI2 the difference from ordinary W is only −.021 [−.051, +.005]. The artificial test deliberately removes available data.
- [Transfer the new W input](transfer.md). Substitute hourly means from MagNet, requiring 45 jointly valid minutes. Keep the parameters, annual reset, older history and targets. In 2011–13 ordinary W loses 1.247 nT. Matching the available positions by further restricting OMNI2 first costs 1.178. At those positions switching values costs .073 [−.025, +.183], then allowing the remaining MagNet positions costs −.005. Switching values in 2019–20 changes the score by −.108 [−.196, −.028]. Neither the physical parcel nor the receipt time is identified by matching timestamps.

| MagNet segment | Targets | Tree, 3 comparisons | Tree, 18 comparisons | Ridge, 18 comparisons | Attention, 18 comparisons |
|---|---:|---:|---:|---:|---:|
| 2001–04 | 8,423 | −.104 [−.193, −.015] | −.104 [−.216, +.008] | −.044 [−.172, +.084] | −.066 [−.178, +.046] |
| 2011–13 | 6,983 | −1.049 [−1.744, −.355] | −1.049 [−1.920, −.179] | −.983 [−2.189, +.223] | +.011 [−.250, +.272] |
| 2019–20 | 4,103 | −.464 [−.878, −.050] | −.464 [−.982, +.054] | −.008 [−.060, +.045] | +.063 [+.014, +.113] |

These differences are Dst RMSE in nT, mean prediction after intact-gap training minus ordinary W. The first simultaneous family covers the three primary tree comparisons (`transfer/joint.csv`). A [subsequent analysis](learners.md) includes both archives and all three learners (`families/joint.csv`). With 18 comparisons, one improvement and two deteriorations exclude zero. The other deterioration is attention on the original archive in 2019–20, +.066 [+.012, +.120]. All three attention seeds lose on MagNet in that period. The tree's intact-minus-dispersed changes on MagNet are +.024, +.020 and −.015, with every pointwise block interval crossing zero. The results support sensitivity to missing inputs. They do not establish a general advantage for the authentic pattern over column shuffling.

## Reading uncertainty

Ranges use 10,000 paired resamples conditional on the forecasts. Unless marked as simultaneous, whole-year or 56-day, they are 95% within-year 28-day block percentiles. The final block can be short. Blocks and years travel with their denominators. Empty limits in the CSV files indicate insufficient informative units. Overlapping windows and repeated fits, common solar conditions and small numbers of independent years limit extrapolation. The studies overlap earlier D2 tests. No choice of a period, model family or uncertainty unit creates a blind test.
