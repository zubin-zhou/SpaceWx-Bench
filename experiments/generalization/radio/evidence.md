# What does a new radio flux forecast add?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

MAE in sfu. A negative difference favors the first entry. Unless otherwise indicated, intervals are paired 95% percentile intervals from 10,000 within-year 28-day block draws. These estimates condition on this historical archive, the time convention and the fitted models. Use full calendars and the named periods when comparing methods.

## The observation available at the decision

The fixed combined rule takes an eligible DAYPRE forecast, then WEKOUT, then persistence. On 1,096 target days in 2023–25 we find the following. The last two columns compare exactly the same predictions to two alternatives. The first baseline uses dated DAYIND observations. The second also admits a strictly newer observation already present in section IV of a released RSGA.

| Hours to midpoint | Combined | DAYIND | With RSGA observation | Combined − DAYIND | Combined − updated |
|---:|---:|---:|---:|---:|---:|
| 72 | 23.529 | 19.592 | 19.539 | +3.937 | +3.990 |
| 69 | 15.890 | 19.592 | 16.068 | −3.703 | −0.179 |
| 48 | 15.760 | 16.050 | 15.997 | −0.290 | −0.237 |
| 45 | 12.168 | 16.050 | 12.029 | −3.882 | +0.139 |
| 24 | 12.102 | 11.980 | 11.936 | +0.122 | +0.166 |
| 21 | 8.646 | 11.980 | 7.821 | −3.334 | +0.825 |

At 21 h the first contrast is −3.334 [−4.226, −2.466]. The **post-score** additional observation check gives +0.825 [+0.189, +1.408]. An observation dated the decision day is available on 1,083 dates. The latter difference is +0.019, +1.669 and +0.784 in the three years. In January–September 2026 it is −0.377 [−0.956, +0.261]. Comparing a prediction and the observation printed in the **same RSGA** in 2023–25 gives +0.453 [−0.113, +0.967] at 21 h. This question differs from the combined service comparison. Products at the same center may share information.

Delaying access only to the extra observation by 15 minutes gives +0.800 at 21 h. A 60-minute delay gives −3.290 and the 180-minute delay also gives −3.290. The minute-by-minute comparison is especially sensitive at 22:01, when HTTP evidence for many RSGA copies qualifies but the next WMO transmission minute has not fully elapsed. The combined minus updated gap on the preceding day is +4.230 at 22:01 and +0.866 at 22:02. These are **archive proxies**. No observed one-minute operational advantage follows from them.

The [post-score curve](window.md) keeps all 270 minutes, all three dates and all three contrasts. The simultaneous 2023–25 sensitivity band has a half-width of 1.663 over 2,430 positions (1.696 with 56-day blocks). At 23:00, the pointwise +0.825 gap therefore includes zero under this wider check. Repeated timings reuse the same targets. The 2026 prefix has only 10 blocks and a much wider band.

## Matched changes

On 1,053 matched dates with two DAYPRE origins, moving from 48 to 24 h changes MAE by −3.579 [−4.163, −3.023]. At the same 24 h decision the new forecast scores −0.054 [−0.801, +0.658] against updated DAYIND persistence. Retaining the earlier projected change and substituting the newer observation gives a comparison of −0.982 [−1.819, −0.325]. Scaling the projected change by the remaining observation-to-target day count gives −0.040 [−0.733, +0.509].

Averaging the two orders of substitution allocates −3.625 to the level and +0.046 [−0.390, +0.397] to the increment. The sum is the observed −3.579. This identity describes a change in loss. It cannot identify the forecaster's reasoning. On 1,050 matched 24-to-21 h dates no DAYIND observation date changes. With RSGA observations the date changes 1,047 times. The corresponding allocations move from (0, −3.552) to (−3.821, +0.269).

The full-calendar change in the combined rule from 24 to 21 h is +1.597 during 2013–18, −1.063 in 2019–22, −3.456 in 2023–25 and −2.853 in the 2026 prefix. In the early period, screening forecasts outside [50,1000) before routing changes the 21 h result by −3.100. This screen was prompted by odd inputs. It is neither a physical cutoff nor a repair.

## Chronological learning

Every row below covers all test dates for that period. All models learn a residual from DAYIND persistence. Each year is frozen before 5 December of the previous year. The primary comparison adds daily bulletin fields to the boosted model with observations and weekly fields at 24 h.

| Period | Lead | Days | Persistence | Ridge, both | Trees, both | Trees, both − trees, weekly |
|---|---:|---:|---:|---:|---:|---:|
| 2019–22 | 24 | 1,461 | 3.830 | 3.542 | 3.507 | −0.135 |
| 2023–25 | 24 | 1,096 | 11.980 | 10.587 | 11.325 | −0.236 |
| 2023–25 | 48 | 1,096 | 16.050 | 13.538 | 14.789 | −0.440 |
| 2023–25 | 72 | 1,096 | 19.592 | 16.328 | 18.103 | 0.000 |
| 2026 Jan–Sep | 24 | 273 | 9.392 | 7.535 | 7.962 | −0.363 |

For the focal −0.236 estimate the interval is [−0.392, −0.081]. The year-specific differences are −0.041, −0.708 and +0.042. The leave-one-year-out range reaches +0.001. The 2026 interval [−0.704, +0.037] also includes zero. Ridge with both products has lower 24 h MAE in 2023–25, while its own comparison to weekly-only Ridge is −0.211 [−0.483, +0.049]. See `scores/scores.csv` and `scores/contrasts.csv` for all eight variants, fixed rules, years and the 56-day checks.

**Collection window.** Moving the deadlines half an hour earlier changes route or release metadata on 20 of 15,063 keys and numeric features on nine. Repeating all fits gives a 24 h boosted contrast of −0.178 [−0.330, −0.030] in 2023–25. In the 2024 24 h fold a single training vector out of 3,925 changes. Among 365 test rows with identical numeric inputs, all 365 predictions of the two-product tree model change at tolerance 10⁻¹⁰. The fold-wide change in MAE is +0.153. The 2026 change is −0.085. A difference in many predictions need not imply a large change in loss.

## Data checks that affect interpretation

* Only 24 of 5,021 dates have positive DAYPRE values by 72 h. Of these, 23 have a contemporaneous RSGA with the printed flux dates shifted by one day. Twenty-one agree on all positions, five on both overlapping dates. The intended dates are unresolved. Another rule rejects all DAYPRE issues printed before 20 UTC and reselects before fallback. The main scores preserve the printed dates.
* Of 4,898 DAYPRE issue times, 4,854 align with RSGA dates, 25 are shifted, one lacks comparable dates and 18 are unmatched. In 92 pairs the first flux cell is exactly 100 sfu lower in DAYPRE while the other two match. No retrospective fixes. Separate M, X and planetary Ap checks retain malformed or missing fields.
* All 457 overlapping annual and quarterly DSD values agree. The first and last eligible DAYIND measurements at 48 h can still disagree with DSD. On 1,088 shared focal days there are seven such dates for each. `scores/labels.csv` keeps the same dates across all three verifications.
* Fourteen 45-day files were found outside the expected directory. On 210 March–September 2026 dates the 24 h MAE using only the nominal paths is 8.519, versus 8.186 with the recovered copies. The paired change from restricting paths is +0.333 [0, +0.833] and the other leads are also reported.
* The [D5 peak comparison](window.md) is descriptive. Of 1,096 focal target days, 67 have an M1+ catalog peak within the nominal collection hour, including two with X1+. On 914 dates with no M1+ peak in the target or either input window the 21 h combined minus updated gap is +1.188. On the 180 flagged dates it is −1.022 [−3.383, +0.858], with two other dates lacking complete D5 support. A coincidence does not establish radio contamination. There is no removal of these dates from the main scores.

Read the [comparison plan](protocol.md), [curation log](curation.md), [timing check](timing.md), [scoring conventions](accounting.md), [additional observation study](information.md) and [window sensitivity](window.md) in that order. This sequence records when a check was added relative to inspection of data and losses.
