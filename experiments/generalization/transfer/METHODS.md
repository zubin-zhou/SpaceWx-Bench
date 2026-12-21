# What is fixed in each comparison?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

## Scope and order

The date limits, old results and probe identities are recorded in [scope.json](scope.json). The [design](DESIGN.md) records the questions after earlier archive probes, including some known discrepancies. [Screens](SCREENS.md) specifies parsing and time rules before the new scores. [Robustness](ROBUSTNESS.md) and [resolution](RESOLUTION.md) describe additional diagnostics after seeing results. These are retrospective research records. They are not an independent preregistration or a new blind test.

One target day supplies three scheduled uses, one per forecast step. The target is the observed 10.7 cm solar flux at nominal 20 UTC. A solar flux unit (sfu) is 10⁻²² W m⁻² Hz⁻¹. For target date t and step n, the reading is dated t minus n days. The US service acts then at 23 UTC (21, 45, 69 h). The Belgian service acts one day later at 13 UTC (7, 31, 55 h). The first Belgian forecast covers the decision day. The date ranges below are target days. An issue can contribute just one or two uses at a boundary.

| Code | Dates, inclusive | Primary eligibility |
|---|---|---|
| N96 | 1996-01-01 to 2012-12-31 | RSGA public and internal issue minutes on the same date, both from 20:00 through 22:59 |
| B01 | 2001-06-01 to 2012-12-31 | Both dated printed minutes of a Belgian daily bulletin complete by 13 UTC |
| B13 | 2013-01-01 to 2026-09-30 | Same rule, with earlier eligible Belgian history retained |
| N15 | 2015-01-01 to 2022-12-29 | Earlier US control, original printed-time simulation |
| N24 | 2024-01-01 to 2026-09-30 | Recent US control, original later of issue-minute end and archive timestamp |

These rules assess reported versions under historical clock assumptions. N96, B01 and B13 require explicit dates, one identified reading and three dated forecasts. The Belgian reading must be for the preceding day. We allow exact repeats and retain the latest qualifying unambiguous edition. We reject the entire conflicting group. A time known to the minute is represented at second 59. N24 retains the original rule for reports that become eligible for subsequent history. A late report excluded by a new printed-time screen never seeds later history under that screen. No study uses a future label for forecasts.

Each source supplies only its own history. If the current pair is absent, both methods use the newest eligible earlier reading in the preceding seven issues or 100 sfu. For the main rule let x be the current reading, f the forecast and h the reading in the issue exactly n days earlier. Use f when (f−x)(x−h) is positive and x when it is negative. Use their midpoint on zero or missing h. We test six other fixed comparisons. The alternatives to x are f, (x+f)/2, x+(x−h)/2 and x+clip(f−x,−3,3)/2. A missing trend contributes zero to extrapolation. We also compare direction to the midpoint and the extrapolation.

## Two denominators

1. The scheduled gain is reference absolute error minus alternative absolute error, averaged over every scored use including backups. If a label is absent, the triangle inequality bounds that use's unobserved difference by the absolute distance between predictions. The outer full-calendar envelope adds or subtracts the sum of those distances and divides by the number scheduled.
2. Each complete report supplies three active, scored uses on a single decision date. The association test conditions on this subset to keep exposure fixed across possible groupings. Missing forecasts, missing labels and boundaries are separate exclusions. Each delayed file removes all its gains because the backup is common. We freeze subsequent history. This evaluates an isolated failure at the current decision.

At most k files can fail. Sum each row's signed gains. Sort the positive row sums in descending order and remove the first k or as many as exist. This exactly minimizes the remaining average gain. Under monthly anonymity sort **each column's signed gains separately within each decision year and month**, then group equal ranks. For any fixed j failures in that month, each column loses at most its j largest signed gains. Equal ranks attain all those maxima together. A global sort of the resulting row totals optimizes the allocation across months. Ties in row order cannot change the value. The permissible associations use only the stated retained fields. They make no claim that every synthetic grouping is a plausible solar sequence. Adding the exact integer reading refines the groups. Keeping explicit file keys recovers the recorded links.

The first nonpositive worst gain defines the erasing count. An initial tie or loss has count zero. A disagreement interval includes the monthly count and ends just before the linked count. Its width divided by the number of complete reports is the length of the interval of service rates when counts are rounded down. No rate distribution is estimated. Selective removal can choose individual uses from k files. Separate budgets allow a different set of up to k reports at each step. Neither relaxation is the monthly test.

## Product reconstruction at one deadline

On the 1,006 decision dates of N24 we reuse the original reading history. Swap only today's reading (3HRCON), only the forecast (DAYPRE), or both. One-channel changes require the other field from the original, so the two effects need not sum. The split pair is available if both messages are eligible. Keep one edition of each per day. Check the WMO minute and printed date and time, forecast target dates and same-day index. The latest admissible WMO minute wins, breaking ties by printed minute and requiring agreement on unresolved ties. A second rule takes the first. Literal nonnegative forecast numbers are retained. Nonzero and 40 sfu screens are input-informed sensitivity tests.

Each change in paired gain comes from a lost pair, a newly available pair, or changed values on a common use. Rows inactive under both contribute zero. The main denominator stays fixed. The common-only table conditions on availability. For the additional version range, independently enumerate every admitted pairing per date, sum all its gains, then add the daily minima or maxima. The endpoints are attainable under independent daily choices. They require hindsight and do not describe an operating policy. [Assumptions](RESOLUTION.md).

## Dependence

Within each year, resample 12 whole months or four whole calendar quarters with replacement, preserving all uses within a block. Draw 10,000 common weight vectors across overlapping panels for each length. Recompute denominators. For gains, use a simultaneous band centered at the observed value. Its radius is the empirical standard deviation times the upper empirical 95th percentile of the largest absolute standardized departure among 35 comparisons. Use a separate 21-comparison family for the three latest product substitutions. The two lengths are reported separately. Resampled first-count conflicts are descriptive stability frequencies.

The supplementary 28-day, 56-day and calendar-year checks use positive exponential weights on aligned decision blocks, allowing the weight of each year to vary. Partial blocks stay in the sample. This is a sensitivity test, particularly for the short N24 period. None of the bands accounts for prior exploration or implies future performance.

## Files

* `inputs.zip` contains 22,261 input and status records in `events.csv`, a 1996–September 2026 daily verification series in `target.csv`, counts and credit. Only the events are read by forecast issuance. `issued.json` and `editions.json` commit to predictions before the scoring step. `predictions/issued.zip` records the simulated dates, eligibility, current identifiers, history and backup. Forecast columns including `x` are integers in **half-sfu**, while `prior` and `backup` are in sfu. `selection.csv` logs dates with source records. The scheduled roster includes unavailable dates too.
* Under `tables/`, `mae.csv`, `calendar.csv`, `linked.csv` and `later.csv` report all rules, periods and screens. `curves.zip` contains all integer budgets on the primary panels. Signed sums suffixed `2` are in half-sfu. Divide by twice the corresponding number of uses for the mean in sfu. Thresholds and file counts are integers. `metadata.csv`, `grid.csv`, `margins.csv` and `overlap.csv` cover group detail, fixed rates, nonnegative improvement requirements and exact overlap.
* `aligned.csv` restricts dates to common target windows, then to identical complete target triples. `years.csv` and `delete.csv` use decision years. `means.csv`, `stability.csv`, `bias.csv` and `year_mix.csv` cover the block analyses. In `year_mix.csv`, 366 denotes a whole calendar year.
* `availability.csv` and `identity.csv` distinguish dates and uses. `products.csv` has all 1,008 estimates. `influence.csv`, `leave_day.csv`, `editions.csv`, `version_choices.csv` and `predictions/editions.zip` give daily influence and version witnesses. `witness.json` concerns table reproducibility. `examples/` is the [CSV exercise](ADAPTER.md). See [source credits](SOURCES.md).
