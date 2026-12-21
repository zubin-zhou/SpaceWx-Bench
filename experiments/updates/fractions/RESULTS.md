# Four retrospective tests of forecast revisions

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

The unit of analysis is a scheduled decision. Keep the target, deadline and verification common. Let G be the old squared loss minus the new squared loss and V the mean squared change. A positive G favors updating. A half update gains G/2 + V/4 over holding. Absolute error has a separate analysis. Never sum scores across tasks.

These tests extend the frozen research edition. The questions were developed in three passes after earlier scores became available. They use the same historical sample. The numbers in brackets below are approximate simultaneous bands from the last family, by default 28-day blocks within year and whole transfer orbits. A second calculation uses 56 days. There were 174 positions per family and 154 with estimable uncertainty. The remaining 20 are retained without intervals. A bound over missing values conditions on the actual calendar and the specified set of possible labels. It cannot bound sampling error or guarantee future performance.

## D1. How much benefit comes from a first forecast?

The 692 newer 24 h decisions have 671 observed values. Only a 72 h forecast can precede the 24 h forecast of the same hour on the 48 h grid. A complete four-channel fit replaces an available older fit on 452 verified dates. On 42 it provides first coverage. The remaining 177 hold the chosen baseline. Both comparisons below use the same forecasts on dates that admit two strict forecasts.

| Backup when the old forecast is unavailable | Replacements, gain | First coverage, gain | Total mean gain |
|---|---:|---:|---:|
| Latest magnitude, otherwise training mean | 1.347 | 9.457 | 1.500 |
| Magnitude-history regression, otherwise first backup | 1.347 | 0.991 | 0.970 |

Units are nT². The first 42 contribute 0.592 or 0.062 to the total. On the first service, the full-step band is [−0.548, 3.547]. The half step gives 1.333 [0.398, 2.268]. All 21 missing field targets can be left unbounded above for absolute loss. The resulting calendar MAE improvement ranges from 0.137 to 0.175 nT. For squared loss the lower endpoint crosses zero at an assumed missing-value ceiling of 49.21 nT. This number is a tipping point, not an assumed physical maximum.

In the nested fit test, plasma speed and density added to magnetic magnitude and Bz lower 24 h MSE by 1.015 on 494 complete verified windows. The four target-year estimates are positive and deleting the single largest squared change gives 0.831. The 28-day lower limit of +0.002 is close enough to zero to change at a nearby Monte Carlo rank. The direct comparison to a simpler magnitude-only fit gives 0.846 [−0.165, 1.857]. On 452 matched targets the plasma increment is 1.035 at 24 h versus 0.273 at 72 h. Their difference, 0.762 [−0.600, 2.125], does not establish a lead interaction. The 48 h estimate of 0.336 uses different targets.

A separate eight-way substitution on the 452 pairs assigns 0.164, 0.591 and 0.593 nT² to updating the magnetic history, plasma history and fitted map, averaged across the six orders. All three bands include zero. MAE instead allocates 0.110, 0.010 and 0.035 nT. The fits use different target lags, and hybrids may never co-occur in nature. No channel is identified as a causal driver.

## D3. Is the reading or the fitted map doing the work?

Train on one source mission before 2023, then test on the other mission with no target-mission adjustment. On points with two latest readings, preserve the 72 h autoregressive map and replace just its reading with that available at the 24 h decision. Equal-orbit gains on verified targets are 2,725 [1,444, 4,007] for Solar Orbiter (349 dates) and 1,203 [72, 2,335] for Parker Solar Probe (193). Changing only the map gives −318 and −2,473 with both bands crossing zero. Averaging over both change orders preserves the positive reading effect. Model parameters, orbit coverage and instruments differ between directions.

The service test below instead requires a latest value, 4 of 6 and 18 of 24 hourly readings. A missing old issue falls back to 400 km/s. Keep all newer targets in the schedule. Give each orbit equal weight, averaging the contributing dates within it. The observed and complete-calendar estimands therefore also differ in their denominators.

| Target mission | Verified / scheduled | Observed G | Full G range | Half-step minimum | MAE range, no speed cap |
|---|---:|---:|---:|---:|---:|
| Solar Orbiter | 419 / 522 | 5,340 | [−165, 9,231] | 1,041 | [11.40, 22.14] |
| Parker Solar Probe | 349 / 818 | 632 | [−2,016, 3,113] | −745 | [0.022, 5.884] |

Squared differences use (km/s)² with missing speeds allowed in [125, 1000] km/s. For Solar Orbiter, any positive share below 0.9632 improves over holding. The half-step guarantee survives removing each of six orbits in turn. Expanding support to [0, 1500] takes the boundary down to 0.3767 and removes the half-step guarantee. Parker has no guaranteed positive share under either squared-loss specification. With missing outcomes tied at the two forecasts' midpoint except for adverse extremes, 48 of 62 active missing Solar Orbiter targets can erase the full advantage versus just 2 of 44 on Parker. This is a sensitivity calculation, separate from observed verification.

The very small positive Parker MAE lower limit is for this calendar only. It fails after five of the eleven individual orbit deletions. The corresponding Solar Orbiter lower limits remain above 10 km/s. Do not turn the contrast into a statement about spaceflight instrumentation.

## D4. Does a detailed forecast give better timing?

At 12:35 UTC on the day before the target, select the latest eligible IEM DAYTDF issue, respecting both stamps. Compare the eight Kp bins with the same forecast's daily mean broadcast across the day. A default Kp of 2 is identical under the two actions. This compares what to retain from an available bulletin. The separate latest-cycle comparison against an earlier report has a different estimand.

| Era | Days with any forecast / calendar | Twice the alignment | Profile variance | Full minus flat benefit | Hits / expected hits at the same warning count |
|---|---:|---:|---:|---:|---:|
| 2013–19 | 2,189 / 2,556 | 0.083 | 0.349 | −0.266 | 62 / 57.625 |
| 2020–22 | 0 / 1,096 | 0 | 0 | no contrast | no warnings |
| 2023–25 | 766 / 1,096 | 0.057 | 0.285 | −0.228 | 54 / 45.500 |
| Jan–Sep 2026 | 273 / 273 | 0.030 | 0.436 | −0.406 | 15 / 17.125 |

For centered forecast p and observation z the benefit is 2 mean(pz) − mean(p²) in Kp². The alignment is detectably positive only in the first period. Full use loses in both squared and absolute error in all three active periods under both settings. The pattern remains on dates with the latest release and under the later printed-clock NCEI and estimated-index checks. No calendar was pooled. The daily-mean comparison does not show that replacing the previous release hurt. The final cycle versus holding the earlier one has total gains of −0.005, 0, −0.011 and +0.037, with no resolved total effect.

A forecast of Kp ≥ 5 in any bin detects 39 of 139 storm days in 2023–25 with 77 false alarms. Flattening gives 8 hits and 7 false alarms. A more revealing control keeps all 252 three-hour warnings and compares their hits to every circular shift of the same day's path. The original has 8.5 excess hits, but its band includes zero. The excess is negative in 2026. A profile amplitude fitted only on 2013–19 (3392/28529) gives gains of +0.0027 and −0.0026 over flat in the two later panels. Neither resolves a benefit. The diagnostic does not imply reliable storm timing or a safe rule for warnings.

## D5. One update can survive every label but fail some users

Score an X1-or-larger UTC peak-day event. A midnight decision counts 24 h from the end of that day. It compares using all eligible slots against withholding the final group of slots, while allowing an older release to arrive by that same deadline. All forecasts use the same binary verification each day. R3+ is a proxy for this task. It does not directly measure radio outages.

The [earlier archive audit](../evening/curation.md) had already established that only two DAYDSF messages carry the required X table. The original combination with DAYTDF is effectively a twice-daily control. Keep the 4,867 first valid DAYPRE tables as a distinct service with DAYTDF. No substitution at the same nominal slot. Scores below are 1,000 times the reduction in Brier loss. Bounds also free days with no listed flares. The service columns are not independent replications.

| Era | DAYDSF control | DAYPRE service | Common interval beating hold and full |
|---|---:|---:|---|
| 2013–19 | 0.762 [0.262, 0.958] | 0.196 [−0.093, 0.494] | none |
| 2020–22 | no updates | −0.506 [−0.652, −0.506] | none |
| 2023–25 | 0.500 [−0.577, 0.500] | 1.142 [0.521, 1.507] | (0.57468, 0.69186) |
| Jan–Sep 2026 | 3.526 [3.526, 4.625] | 3.408 [3.041, 3.408] | none |

These brackets are **label bounds**, not sampling bands. In 2023–25, 34 days are free, seven of which affect each update comparison. Two relabelings suffice to erase the control's advantage. None suffice for the second service. Its incremental advantage over the control ranges from +0.295 to +1.810 under a shared verification, narrower than separate extrema. Sampling bands for both full gains and their difference include zero.

For the control the interior fractions beating both endpoints for every admissible label are (548/2051, 1419/2051). For the DAYPRE service they are (8257/14368, 1). The intersection certifies a historical comparison. At 3/5 the smallest benefit over either endpoint in either service is only 0.0266 in these scaled units. No fraction has that property across the other periods. With a cost c for action and a loss of 1 for missing the event, the full DAYPRE revision beats holding for 32% and loses for 7% of the unit cost interval under the catalog. Even its favorable Brier label bound leaves 4% of costs worse under every admissible label. Length on the cost axis is not a distribution of users.

## What is new here?

Forecast revision, [movement and uncertainty reduction](https://doi.org/10.1093/qje/qjaa043), [multiple-lead probability scoring](https://doi.org/10.1287/mnsc.2016.2720), [Murphy diagrams](https://doi.org/10.1111/rssb.12154), [geomagnetic evaluation](https://doi.org/10.1029/2018SW002067) and [SWPC flare verification](https://doi.org/10.1029/2025SW004546) all predate this analysis. This contribution is the auditable connection of specific source files, versions, backups and matched targets to the set of conclusions that survive disputed verification. The same test can be applied to new participant predictions. The loss identities themselves are elementary.
