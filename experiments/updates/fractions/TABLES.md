# How to read the reported files

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

The four task codes in CSV files are `Wind` for D1, `psp` and `solo` for the target missions in D3, `Kp` for D4 and `X` for D5. Times use UTC. `2026-Q3` means January through September inclusive, not the third quarter alone. Use `period` and `part` with the task and comparison keys. Never stack the three stages as additional test samples. Blank cells denote quantities that do not apply or cannot be estimated. The first two stages are retained for provenance. Read `final/stress_bands.csv` for the broadest sampling check.

## First pass, 11 CSV files in initial

| File stem | Contents |
|---|---|
| scores | Paired endpoint, movement, half, finish and absolute loss for each main panel and component |
| slices, units | First coverage, replacement, no new issue, input status, directions, complete comparisons, and separate issue-fold or orbit scores |
| sensitivity | Whole Kp forecasts, estimated-index targets and X catalog conventions. For earlier X years where the legacy scaling does not apply the initial scale column repeats the catalog. Use `second/x_labels` for explicit availability. |
| bounds, wind_missing | Common unknown outcome ranges for D3 and D5, and active missing Wind dates by direction |
| factor | Transfer update in both orders |
| shifts, costs | Eight within-day phase offsets and 99 integer action thresholds |
| bands, sim_max | The first 104 positions per setting and draw-level maxima over the simulated panels |

All losses use old minus new unless named otherwise. `gain` measures the difference in mean squared loss, including Brier loss on binary outcomes. `half` compares hold with the midpoint and `finish` compares the midpoint with full adoption. `residual` equals G − V where V is mean squared movement. For physical predictions the root of each pooled MSE gives RMSE. MAE is in original units. For probabilities the absolute deviation from a binary outcome is a diagnostic only. Use Brier or the explicit cost model for decisions.

`strict_base_72_24` offers a complete 24 h forecast to a service holding an earlier strict 72 h forecast for that target. Without an old issuance, `base` is current persistence with a training-mean backup for Wind, or 400 for transfer. `current` is the original Wind magnitude regressor with a fallback or the latest speed if available, otherwise 400. Without a new issuance both retain the old choice. `flex` permits the latest speed alone for D3. `field_filled` compares Wind magnitude service to the four-channel training-mean-filled fit. Input states from the public Ridge projection are descriptive. The raw Wind fit separately verifies channel masks. `read` and `map` are one-factor substitutions from the earlier forecast, `read_last` and `map_last` add the remaining factor. `both` updates both.

Kp and X use M2/P2/M1/P1 at 00:30/12:30 two and one dates before the target, with five minutes of grace by default. A complete message must be eligible. The printed and WMO minute stamps enter as recorded. This proxy has no measured seconds of network delay. The older arm excludes the latest nominal cycle at that same decision. The default absent-file predictions are Kp 2 or 5%. The nominal midnight targets use the end of the UTC target date as their lead reference. Midnight admission is strict. Evening slots E3/E2/E1 at 22:00 enter in addition to M and P. The original `48_24` holds the E2 cap through target midnight, then allows M1/P1/E1. It uses DAYDSF and DAYTDF.

## Follow-up, 26 CSV files in second

| File stem | Contents |
|---|---|
| nested, nested_omit | Four Wind channel sets, mean and persistence controls by schedule and fit-year deletion |
| hybrid, orders, contributions | Eight pairs of input windows and maps, six orders, mean contributions and the same-fold sensitivity |
| wind_limits, wind_service | Unbounded-magnitude sensitivity and first coverage accounting |
| transfer, transfer_tips, transfer_effects | Orbit deletions, support and availability stress, counts relative to a tie, two-factor marginal values |
| profiles, alignment, phase_check | Full Kp path vs flat, rounded thirds, forecast median, ap-based scalar or 2. Shape decomposition and eight phase controls |
| kp_events, kp_files | Storm detections, misses, false alarms and file reuse |
| x_details, x_sources, x_slots | Eligibility, changes, year, seam, archive, coverage, earlier slots and fallback comparisons |
| x_labels, x_bounds, x_tips | Alternative verifiers, common outcome ranges and minimum disputed label changes. Assignments are hypothetical, never corrections. |
| x_costs, x_actions | Unit missed-event loss and action cost at every integer percentage from 1 to 99, plus counts |
| extended, extended_max, omissions | 150 positions per setting, simulated maxima and year or orbit deletion |

`mag` uses magnitude and GSM Bz. `b` uses only magnitude. `plasma` uses speed and proton density. `all` combines the four. Hybrid bits are magnetic history, plasma history, model map in that order. A one selects the newer quantity. Reading and map effects average marginal changes across both possible orders for D3. Day-profile variance and alignment use centered eight-bin vectors. Half-amplitude and full-amplitude gains compare to repeating the predicted daily mean. The integer-thirds control rounds half upward. The ap control uses the standard lookup, daily arithmetic mean in ap and nearest inverse with the lower grid point on a tie. The UTC-pattern and event-day groupings are verification diagnostics. In the alignment table `leave_gain` is twice the inner product after subtracting the mean predicted pattern on the other days of that group. It is an alignment term only.

`DSF_TDF` uses eligible first DAYDSF and DAYTDF. `PRE_TDF` keeps DAYPRE separate from DAYDSF. `PRE` or `TDF` alone permit only that product. `cap` compares the two sets of eligible slots at the later deadline. `own` evaluates the older arm at its earlier deadline. `disputed` allows conflicts and incomplete event reporting. `wide` additionally frees days without a cataloged flare. The two sets are sensitivity scenarios. The same uncertain case receives one label within a comparison. `x_tips` records integer numerators, denominators, witnesses and the extremum with one fewer flip. A blank minimum means no possible sign erasure. A zero denotes a nominal tie.

## Final stress test, 12 CSV files in final

| File stem | Contents |
|---|---|
| stress_bands, stress_max, stress_omit | All 174 positions per setting, simulated maxima, added year or orbit deletions |
| absolute, control, tail | Absolute-loss endpoints, direct nested baselines and single-case or year checks |
| fractions | Guaranteed open intervals for interior update shares. `upper` bounds improvement over hold. `lower_both` and `upper` together give the interval beating both. The separate theoretical `safe_boundary` can extend beyond the unit interval. |
| phase_warnings, transport | Hit counts at equal warning volume and performance of the fixed 2013–19 amplitude |
| shared | Difference in the two Brier gains with the same outcome on each date, compared with separate extremes |
| utility, utility_curve | Lengths of better and worse real cost regions and the affine gain on every half-percentage segment |

Intervals use paired resampling of whole calendar blocks starting on January 1, with a new set of draws for each year, retaining the final partial block. Shared year draws couple comparisons. The length of the calendar prefix determines the available blocks, with normalized uniform draws shared across unequal prefixes. Test orbits are drawn with replacement within each target mission. The maximum centered absolute deviation divided by each column's own bootstrap SD gives the simultaneous multiplier. Undefined variation or fewer than two blocks with a nonzero loss sum suppresses that position. Estimate and bootstrap SE are conditional on retained fits. The two settings are distinct checks. Neither accounts for all previous exploration or dependence beyond the units.

For a curve record, divide `left` and `right` by 200 to obtain the open-left, closed-right cost segment. Divide the two gain numerators by `denom` and interpolate between them. The left value is the right limit. At the boundary itself use the previous segment. Acting costs c whether or not the event occurs, missing an event costs 1, and other cases cost zero. The action is taken if the forecast probability is at least c. Twice the integral is the Brier gain. `low_better` measures robust improvement and `high_worse` robust harm. These are lengths, not counts of affected users.

## Two additional public inputs

`choices.csv` contains only comparison, grouping and schedule metadata for 28,242 simulated decisions. `groups.csv` contains 429 sums by Wind target year or transfer orbit. Divide observed sums by `verified`, and full-calendar contributions by `scheduled`. Weight each represented orbit equally for D3. For Wind pool numerators and denominators across years. The two key projections contain no observation-derived fallback values, timestamps paired with truths or raw Wind and transfer samples. See `regroup.py` for a standard-library reconstruction.
