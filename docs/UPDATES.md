# Forecast updates and the cost of missing a deadline

A scheduled update can be missing even when an older forecast for exactly the same target is available. This collection lets you compare the older forecast with a current fallback, then test how the conclusion depends on the archive. All data are historical. The unit of evaluation is one decision for a variable, location and target interval. Never add the rows of different tasks as though they were independent cases.

[Source acknowledgements and terms](UPDATE-SOURCES.md) · [Template manifest](../experiments/support/benchmark/update-tasks.json) · [Output schema and hashes](../experiments/support/benchmark/update-results.json) · [Source repository](https://github.com/zubin-zhou/SpaceWx-Bench)

## Time and scoring rules

Times use UTC. Numeric leads refer to the start of an interval unless explicitly marked as end leads. A row can fail an input rule, a forecaster can abstain, an archived file can be missing and a measurement can be absent. Keep those four states separate. The benchmark retains all scheduled rows through the coverage calculation.

1. Construct issue keys without looking at future eligibility, model output or target values. Use the orbit, task, instrument and fixed calendar as applicable.
2. Restrict input histories to what was available on the declared clock. Train only on eligible earlier observations. Save dated predictions or omissions. Keep the original fit when reusing a prediction across years.
3. At each deadline take the newest eligible scheduled forecast for the exact target. Eligibility can change with time. Never substitute a forecast of another hour. Route the fallback before opening test outcomes.
4. For **direct** comparisons intersect the two actual forecast sets with measured targets. For **complete** services apply the declared fallback and compare on every measured target. Separately report what missing measurements could change on the entire schedule. A missing outcome never counts as a correct forecast.
5. The primary loss differences are first minus second, or later minus earlier. Negative favors the first or later option. RMSE uses the square root after averaging squared errors. Calibration and alert diagnostics use explicit probability or physical thresholds. No score combines unlike units.

The source calendar is fixed at 13 December 2026 15:09:54. The core source snapshot predates 12 December 2026 15:28:13. A retrospective product can provide a valid label while being unavailable as a predictor. The D1–D3 one-hour latency after the end of an input bin is a simulation. Bulletin headers, WMO timestamps and HTTP modifications are historical evidence with different limitations. None proves individual receipt.

## Multi-horizon calendars

| Family | Test calendar | Target and issue rule | Scheduled rows across 24, 48 and 72 hours |
|---|---|---|---:|
| Registered D1 | 2023 to October 2026 | Hourly Wind field magnitude at 48-hour issue spacing | 2,076 |
| Registered D2 | 2023–25 | Hourly Dst every three hours | 26,256 |
| Registered D3 toward Solar Orbiter | Held-out orbits | Local hourly radial speed at daily issues | 1,566 |
| Registered D3 toward Parker Solar Probe | Held-out orbits | Local hourly radial speed at daily issues | 2,421 |
| Rolling D2 early | 1975–84 | Dst, Kp, entry | 87,624 / 87,624 / 87,627 |
| Rolling D2 historical | 1997–2009 | Dst, Kp, entry | 113,904 / 113,904 / 113,907 |
| Rolling D2 recent | 2023–25 | Dst, Kp, entry | 26,256 / 26,256 / 26,259 |

The registered and recent rolling Dst calendars overlap, with different fits. Keep them separate. D1 uses nT, Dst uses nT, Kp is the planetary index, speeds use km/s. D3 names denote the test craft. Fit on the other mission. Use the local measurement history at inference. Compare within represented orbits, then give each orbit equal weight. For missing speeds the documented sensitivity domain is 125–1,000 km/s.

An issue at `t` uses 24 hourly bins starting at `t−25` through `t−2` hours. Forecast the bin starting at `t+h` for point targets. Kp uses three-hour bins with OMNI codes converted to thirds. It never enters the input window. The entry event is whether an hour with Dst ≤ −50 nT following 24 hours above −50 occurs in `[t+h−24,t+h)`. This lead is to the **exclusive end** of a 24-hour window. Consecutive issues can include the same event. Ongoing storms stay on the calendar.

At a given issue, the three leads predict different intervals. For the same target, align different issues. For example, the 24-hour decision can try the 48-hour and then the 72-hour forecast. Wind has no matching 48-hour intermediate issue. The full schedule includes boundary decisions. The aligned schedule requires the relevant earlier **slots** even if no forecast was produced. See the registered and [rolling](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/epochs/protocol.md) definitions for training and quality gates.

### D2 · Does the old information help?

[Fixed mixtures](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/epochs/blend.md) and [annual learned rules](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/continuity/protocol.md) are different experiments. Both change a value only on a failed strict update with an earlier strict prediction available. Score the entire aligned service. On other rows keep the strict forecast or the current fallback. The controls distinguish alignment with the verifying target from shrinkage to an earlier training mean.

* The `blend` tables keep the three original periods. At one half, mix the fallback with the earlier forecast, its training mean or a shorter lead at that earlier issue. The last choice predicts the previous day. It is a diagnostic. A quadratic in the constant weight gives all ties and orderings on the observed set. Its test minimum must never supply the weight used in an evaluation.
* `continuity` covers every year from 1975 through 2025. Require the issue and the entire target in the same year. Fit the missing 1985–96 and 2010–22 folds with the rolling protocol and preserve the other forecasts. This gives 1,334,025 individual keys before alignment. In 2023–25, 8,696 Dst comparisons survive the within-year requirement versus 8,744 in the original rolling calendar. Archive reuse limits independence.
* From 1980, learn nonnegative weights on the older prediction and its training mean. The weight left over stays on the current fallback. Use test forecasts made on the five preceding years, dropping outcomes not yet released before the 5 December cutoff. Fit each task and fallback separately. Compare both predictors against each alone and against fixed rules. Show paired intervals for years as well as 28-day blocks. The full replacement, half mixture and two-input policy are distinct candidates. The six released [sums per block](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/continuity/audit.md) support arbitrary **annual constant** weights without disclosing the full hourly observations.
* Score the previously fixed rules separately on 19,515 January–September 2026 keys using the [versioned prefix](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/continuity/version.json). The joint audit covers 1,353,540 keys and 468 annual fits. There are 611 learned weight sets for 1980–2026. Among the 2,160 aligned Dst targets in 2026, 294 lack a complete input and 140 have an eligible older forecast. Replacing the current native model raises RMSE by 0.230 nT (28-day interval +0.049 to +0.561). The precomputed Dst weight for the older prediction is zero with this fallback. Dst is provisional and availability is simulated.

### D2 + D4 · Same-bin probability prediction

At each three-hour issue predict whether GFZ Kp in the bin starting 24, 48 or 72 hours later reaches 5. The [base comparison](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/epochs/exceedance.md) learns one combination on 2023–24 predictions and freezes it on 1 February 2025. It withholds the verifying label during test inference. The [later comparison](../experiments/replication/protocol.md) retains calibration and compares annual retraining with a fixed 2025 base model. The [participant task](../experiments/replication/README.md) separates lead and clock directories, with 52,488 training rows and 43,416 test keys. Repeated clocks and targets are dependent. This is separate from learning on the two scheduled daily reports below.

On all 24 h decisions using printed times, the joint Brier score minus the classifier score with matched calibration is −0.00217 for February–December 2025 and −0.00121 for January–September 2026. Both paired 95% intervals span zero. The later secondary WMO interval excludes zero. At 48 h some issues have no eligible bulletin. At 72 h all paired methods use the same classifier backup, so identical scores reveal nothing about the value of an unissued bulletin.

### D2 · Distinct entry warnings

The [warning task](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/entry/protocol.md) reuses earlier forecasts. An entry is the first hour at or below −50 nT after 24 hours strictly above that level. Each probability covers a 24-hour interval with its left edge included. The 24, 48 and 72 h end leads allow 0–23, 24–47 and 48–71 h of warning respectively. Unavailable inputs and ongoing storms never remove an issue.

| Template | Validation year | Test starts | Test windows per end lead | Distinct entries |
|---|---:|---|---:|---:|
| `warnings/early/entry` | 1975 | 1976–84 | 26,297 | 309 |
| `warnings/historical/entry` | 1997 | 1998–2009 | 35,057 | 279 |
| `warnings/recent/entry` | 2023 | 2024–25 | 5,841 | 54 |

Keep every row. Estimate thresholds from the first year's 2,680 windows per lead, with the label available before 5 December. At each lead take the lowest observed cutoff that caps the strict exceedance fraction on validation negatives at 5%. Apply it unchanged to the remaining stream. The actual test fraction can be much higher. Also simulate one message followed by 24 hours of suppression, without restarting at a year boundary. The lead of the first covering message measures warning time. A zero-hour match counts as a hit but gives no advance notice.

Compare the native tree with reuse on the same target intervals and report hit counts **and** false alarms. The verification files under `entry` give all cutoffs, all windows, distinct detections, yearly results, the full lead distribution and paired block contrasts. The `fixed_reuse` controls inherit the immediate service's cutoff. The other variants each use their own validation cutoffs. The rolling study uses a different test calendar that includes these validation years. These are retrospective index targets. No probability threshold has been approved for operational use.

### D2 · Two historical input archives

[Paired protocol](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/streams/protocol.md) · [Matched fits and label versions](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/streams/support.md) · [Missing runs and final label check](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/streams/diagnostics.md)

A separate Dst experiment asks whether the same +24 h updates lack 24 continuous hourly inputs and have a strict +48 or +72 h prediction for that target. Keep the scheduled decisions aligned at all three leads. Use only speed, density, GSM Bz and field magnitude from the relevant archive, without Dst history. The same UTC key need not represent the same plasma or receipt time. This is a comparison of archived inputs under a simulation, with no measurement of operational availability.

| MagNet segment | Evaluation interval (UTC, inclusive months) | Aligned +24 h issues | Recoverable with M45 / O / both |
|---|---|---:|---:|
| `test_a` | June 2001 – April 2004 | 8,487 | 2,545 / 970 / 294 |
| `test_b` | January 2011 – May 2013 | 7,023 | 1,396 / 255 / 41 |
| `test_c` | June 2019 – October 2020 | 4,119 | 682 / 94 / 22 |

* M45 requires 45 jointly valid minutes per hour in MagNet's L1 real-time solar wind archive. O requires all four quantities in processed OMNI2. M1 relaxes M45 to one minute. M60 requires 60 and has no eligible training hours. The corresponding gate counts are retained with no M60 model. Each forecast uses cells starting at `t−25` through `t−2`. Verify the hour key at `t+h`, which MagNet associates with an average beginning about 30 seconds after the key. The last allowable target in each segment is 22 UTC on its last day or earlier.
* All fits use 16 February 1998 through December 1999, frozen on 1 June 2001. Train the same model family per lead. Compare both sets of numerical forecasts using identical evaluation dates and a common label source. Alternate scores replace challenge labels with OMNI2 Dst. Every OMNI2 value on the last segment matches Kyoto Final. The MagNet challenge values often differ. Retain both series of scores.
* The full 58,959-row `streams/Dst` template has the columns `segment,lead,issue_utc,target_utc,M45,O`. Provide a prediction in nT in **both** columns on **every** row. The paired task fixes the gate. The model must work on incomplete inputs for the current fallback. The scorer routes the most recent eligible strict forecast for each target, retaining the original fit. If none qualifies it uses the supplied current fallback. `0` in a source-lead column denotes this fallback. No Dst outcome is provided with the forecasts.
* `gates.json` encodes three issue-level gate series per segment at a three-hour cadence from `start_utc` through `end_utc` inclusive. A 1 means a complete 24-hour history. These flags are deterministic summaries of the archived input histories, independent of verification. Later flags are inaccessible at earlier decisions. `recover.py` computes overlap and the mean under all circular shifts of a recovery indicator. The latter gives a descriptive reference conditional on the two counts. Shifted timelines never feed into models.
* `outputs/streams` separates individual horizon losses (`leads`), aligned service replays (`services`), differences between paired RMSE changes (`contrasts`), shared-mask comparisons (`paths`), 27-day deletions (`deletions`), labels (`labels`, `final`), input eligibility (`eligibility`), shared memberships (`overlap`), missing runs (`gaps`) and changes to phase or cutoff (`offsets`). Check the denominator and the named feed. `PM` and `PO` fit on common histories. For the paired service difference, divide each feed's signed squared error change by the sum of its two full service RMSEs, subtract across feeds and average on the full grid. This keeps contributions in nT. The comparison leaves hardware, processing, propagation and measurement delay confounded.

## D4 and D5 · Two targets in one file

For each day, keep both scheduled SWPC issues from two days before and both issues from the preceding day. The slots at 00:30 and 12:30 give cycles 0, 1, 2, 3 in order. Their leads to midnight at target start are 47.5, 35.5, 23.5 and 11.5 hours. Add the within-day bin offset for Kp. These times differ from the registered leads.

| Target period | Days | Kp bins | D4 scheduled cells | D5 scheduled cells | Missing NCEI files / scheduled |
|---|---:|---:|---:|---:|---:|
| January 2023 to December 2025 | 1,096 | 8,768 | 35,072 | 4,384 | 560 / 2,194 |
| January to September 2026 | 273 | 2,184 | 8,736 | 1,092 | 2 / 548 |

Two shared files on 30 December 2025 link the last day of 2025 to the first day of 2026. Across periods there are 2,740 distinct slots and 2,178 retained NCEI files. IEM has 2,065 transmissions, with 2,043 chosen, 17 later versions, four date conflicts and one ambiguous clock. Chronological testing also reports a January 3 start. Recovery uses the first qualifying IEM copy only where the corresponding NCEI file is missing. Previously retained cells stay fixed. Distinct copies can contain different numbers at the same nominal time.

### Data dictionary

Paths below are relative to `experiments/`. CSVs have headers and use empty fields for absence. Join on UTC keys and the stated archive and cycle. Counts in files such as `days.csv` refer to the verification data. Keep those fields out of model inputs.

| File | Key and fields |
|---|---|
| `kp/data/updates.csv` and `kp/data-2026/updates.csv` | Scheduled time, target bin start, cycle, NCEI filename, printed and HTTP modified times, predicted Kp in integer thirds |
| `kp/data*/observations.csv` | Target bin start and GFZ Kp in integer thirds. Divide by 3 for Kp units |
| `kp/estimated.csv` | Target bin start and estimated planetary thirds from SWPC summaries for a second verification |
| `kp/wire.csv` | Archive member, digest, WMO and printed times, nominal slot, selection state and 16 Kp forecasts in thirds. Keep `chosen` for direct replay |
| `flare/forecasts.csv` | Scheduled time, target date at midnight, cycle, archive, file identity, printed and archive times, availability state, R3+ percentage. Divide by 100 for the submitted probability |
| `flare/data/days.csv` | Daily counts, binary `flux` for an X1+ peak, code and start-time checks, edited XRA label and uncertainty flag |
| `flare/data/peaks.csv`, `reports.csv`, `xra.csv` | Event and report rows for independent verification and date-boundary checks |
| `dispatch/data/gfz.csv`, `dispatch/data/noaa.csv` | Daily Ap, US product, nominal day, parse state, issue and copy clocks, three forecast values and source digest |

Use MAE for D4 and Brier score for D5. The flare label is a GOES long-channel peak of at least 0.0001 W/m² during the UTC day. A qualifying peak alone does not measure radio disruption. The [Kp study](../experiments/kp/protocol.md) focuses on the direct final-versus-penultimate contrast. The [flare study](../experiments/generalization/flare/protocol.md) focuses on complete 2026 decisions using a five-minute allowance on the IEM clock.

| Option | Archive evidence | Decision deadline |
|---|---|---|
| `header` | NCEI printed timestamp | Nominal slot |
| `modified_5` | Later of printed and HTTP modified timestamps at NCEI | Nominal plus 5 minutes |
| `wmo_0`, `wmo_1`, `wmo_5`, `wmo_60` | Later of printed and WMO timestamps at IEM | Nominal plus 0, 1, 5 or 60 minutes |

Availability is inclusive. A future cycle cannot enter an earlier decision even if its timestamp is unusually early. A late posting can enter a later decision for that target. A logged timestamp may postdate the target itself. Inspect `source_available_utc` to see the actual source used. Unresolved Kp forecasts default to 2 and probabilities to 0.05 in the reference services. Changing an archive and a grace duration together does not identify the isolated effect of waiting.

### Reconstructing the copy at a deadline

The [SQLite release](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/vintages/README.md) relates schedules, target intervals, archives, versions and values without observation joins. It includes the 17 later valid transmissions that the first-copy comparison skips and the metadata of five unassigned transmissions. The [replay](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/vintages/protocol.md) requires both timestamps and compares two single archives, earliest versus latest eligible IEM transmission and the earliest eligible copy across sources. On `outputs/vintages` examine coverage, complete and direct scores, and the range of shared backups. A stamp need not equal receipt. The combined service is a historical scenario.

### What the last slot contributes

[Hold the deadline fixed](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/vintages/increment.md). For an earlier decision i and a later decision j, evaluate four choices using the usual fallback.

| Column | Eligible reports by scheduled cycle |
|---|---|
| A | Through i by the earlier deadline |
| B | Through i by the later deadline |
| C | As in A plus cycles i+1 through j eligible by the later deadline |
| D | Through j by the later deadline |

The `total` contrast is loss(D) minus loss(A). The `late` contrast is loss(B) minus loss(A), and `scheduled` is loss(D) minus loss(B). The latter measures what issuing the new cycles adds if the forecaster can already use every older eligible report. In the reverse order, `scheduled_first` and `late_last` measure the two changes via C. Both orders must sum to the same total. A simultaneous arrival can be displaced by the newer report. The two contributions therefore depend on the comparison, and do not identify a causal effect. In `effects.csv` the left and right losses are per-target means, while `hits_delta` and `false_delta` are differences of counts at Kp 5 or probability 0.10. The interval fields use the same complete calendar and 28-day blocks. `old` and `new` use zero-based cycle numbers.

### Missing seconds

The [minute precision study](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/vintages/precision.md) keeps all first-copy assignments. We consider a hypothetical proxy time at any integer second of the recorded minute. For IEM use a decision 90 seconds after nominal. For NCEI use 30 seconds. Only the current slot can have this uncertainty at a particular decision in these data. A shift can affect both days using a single file. There are six pairs of slots, two contrasts (chronological and fixed deadline), two periods, two products and two clocks.

* `precision/files.csv` stores one signed loss change per tied file, task, period and comparison. For example `total_23` gives the change in the chronological loss sum when *delaying* this file, for the last two slots. Empty means outside the comparison. Zero means eligible for the comparison with no net loss change. Keep zeros. Sort the changes. Adding the first or last k values to `early_sum` gives sharp extrema for exactly k delayed files. Read the same bulletin time across all bins and both dates. Extrema for separate comparisons need not coexist.
* `bounds.csv` gives the numerator, denominator, optimistic and delayed scores, extrema and minimal number of delays for a strict sign. An empty minimum means impossible. Integer sums use Kp thirds or squared probability percentages. `grouping.csv` adds the [target-day relaxation](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/vintages/grouping.md). Signs are +1 for strictly positive throughout, −1 for strictly negative and 0 for unresolved, including equality.
* `seconds.csv` restores the real NCEI archive field at each second 0–59. `transitions.csv` gives changes between adjacent seconds with first differences calculated on the numerator. Comparisons are dependent. This diagnostic says nothing about what second a user received a forecast.

### Learning from earlier versions

The [learning protocol](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/learning/protocol.md) freezes fits at 1 February 2025 00:00. Each decision row has `task, period, clock, cycle, scheduled_utc, decision_utc, target_utc` and up to four pairs of values and availability times. Training rows also have `event` and `label_copy_utc`. For each row read only its dated features. Later versions for the same target are in different rows. Preserve chronological splits and the release cutoff.

* Train on 2023–24. There are 5,848 distinct Kp bins and 731 potential flare days. For Kp use the GFZ event at or above 5. For flare training, only 707 edited XRA days are eligible. The archived GOES science versions arrived after fitting and supply test labels only in this task. Among eligible targets 178 bins and 52 days are positive.
* The 2025 test starts on 3 February. The second test covers January through September 2026 with no refit. Two clocks and four decisions expand each target into eight rows. The example has 52,632 training rows before eligibility filtering and 43,560 test rows.
* Compare the unconditional rate, raw forecast, latest-only logistic model and two matched pairs of logistic and tree learners. The timing and history variants know the same availability pattern and latest value. Only history also uses eligible earlier numbers. A cycle-zero comparison checks that they coincide. A dedicated event submission requires every row to contain a probability.

### Missing files and missing labels

For the [common-file study](../experiments/kp/shared.md), fix both task clocks to `header` and keep the two losses separate. `outputs/shared/joint.csv` has all four sign pairs per setting. `independent` is the larger of the two single-task minima. `shared_set` charges once for each file used by either task while allowing different arrival times. `shared_time` enforces one arrival per file. Empty minima exclude only the stated budget range. `budgets.csv` stores integer numerator extrema. Divide by three times `kp_n` or by 10,000 times `flare_n`. The separate [recovery study](../experiments/kp/shared_recovery.md) uses actual held archive differences. Hypothetical endpoints and certificate values never enter the training data.

A shared label must be identical across forecasts verified on the same physical hour or day. The D3 speed intervals, flare catalog assignments and D4 switches between index products address different uncertainty models. They can alter a historical ordering even before considering sampling uncertainty. Do not interpret attainable endpoints as error bars.

### Historical coverage, seven slots and evening reports

The four-slot D4–D5 calendar remains the primary recent comparison. These extensions use overlapping targets and products. Do not pool scores or treat agreement as replication.

| Output directory | What it changes | Main files to read |
|---|---|---|
| `decade` | Earlier DAYTDF transmissions and GOES peaks for 2013–22, compared with the recent panels | `changes.csv`, `bounds.csv` |
| `seven` | Three additional NCEI evening Kp and Ap paths per target, including the third day | `changes.csv`, `ap.csv` |
| `inverse` | Hide Kp forecasts, retain one planetary Ap forecast and test which MAE orderings follow | `paths.csv`, `panels.csv`, `service.csv` |
| `wire-constraints` | Early and revised DAYPRE transmissions. Distinguish new overlap and actual gaps | `selection.csv`, `recovery.csv` |
| `evening` | Class X evening probabilities and R3+ morning and afternoon probabilities | `cycles.csv`, `coverage.csv`, `midnight.csv` |

The [earlier reconstruction](../experiments/generalization/decade/design.md) retains whole Kp values in integer thirds. The older [message selection](../experiments/generalization/decade/curation.md) stops in January 2019. The next selected DAYTDF in the studied archive dates from November 2023. The constant fallback therefore applies throughout 2020–22. Keep the independent [flux-scale and verification checks](../experiments/generalization/decade/verification.md) separate from the reporting-resolution check. Simulated rounding of a fine Kp forecast cannot reproduce a forecaster's original whole-number judgment.

The [evening Kp comparison](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/seven/protocol.md) uses NCEI for both products. Number slots from zero. For target date T, slot 0 is 22 UTC on T−3, followed on T−2 by 00:30, 12:30 and 22:00 and on T−1 by the same three. The primary decision uses both printed and archive times by 00:35, 12:35 and 22:30. Contrast the selected service with the one that withholds the current slot at the same decision. Keep all eight bins together. The oldest 22 UTC slot leads the last bin by 71 h. There is still **no** matching 72 h bulletin on the D2 grid. The [link counts](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/seven/links.md) compare equal forecasts even if late. They never make a later copy available earlier.

Under the [aggregate constraint](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/seven/inverse.md), convert each of the eight forecast Kp thirds to three-hour ap. Round their mean half up. All 3,261 observed paths agree with the same file's daily forecast in this sample. For a proposed aggregate A the allowable sum of ap values ranges from 8A−4 to 8A+3 inclusive. This constraint can tighten the error range even when no unique reconstruction is possible. Column `base` is the alternative's total absolute error in Kp thirds. `observed` uses the revealed forecast. `lo` and `hi` use all jointly admissible paths, and `box_lo` and `box_hi` relax dependence between bins. Divide each sum by 24 to get Kp MAE. Brackets are extrema, with no assertion about the probability of any completion. The witnesses use verifying outcomes and must never enter forecast histories. The alternative product and version can violate the relation. [First versus last by 22:30](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/evening/revisions.md) is a post hoc sensitivity test. In `recovery.csv`, `linked` holds unsupported gaps fixed while `all` also admits every unsupported gap without any aggregate constraint. `allow_nonarrival` permits a lost bulletin to remain unavailable. A violation budget applies to whole files.

The [Class X comparison](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/evening/design.md) uses IEM for all slots, with products DAYPRE and DAYDSF examined separately. The [field check](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/evening/curation.md) found numerical tables in just two DAYDSF records. In `editions.csv` keep the printed and WMO times, digest and occurrence, the selection state and the three future forecasts for each field. `E3,M2,P2,E2,M1,P1,E1` correspond to the seven slots above. `triple` requires P2, E2 and M1 on the same target days. The `first` rule is primary. The `filtered` rule removes selected evening copies before 21 UTC or with a clock discrepancy over one hour. `latest` uses the last eligible copy by 22:30 if available. No later selection may depend on the test outcome. `skip=3` removes the first three target days of a period.

In `midnight.csv` compare all seven slots, the four twice-daily slots or just the three evenings. Use both timestamps **strictly before** midnight 24, 48 or 72 hours before the end of the day, including the nominal gate. In this order the origins are the start of the target day, one day before its start and two days before its start. The common 5% fallback applies on empty support. All 5,021 days through 30 September 2026 remain in the service. `minimum` and `maximum` vary disputed or unresolved labels jointly for both forecasts. `low` and `high` give separate pointwise paired block intervals. Do not mix them.

### Three full days before the forecast day

At 00 UTC **72, 48 and 24 h before the start** of a day, predict the maximum of eight observed Kp bins. A full 72 h is possible for this target through the weekly outlook. Keep the shorter leads for the original subdaily task. See the [protocol](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/outlook/protocol.md), [forecast columns and loss functions](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/outlook/README.md) and [version test](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/outlook/editions.md).

* The `outlook/peak` template has 4,107 keys for 1,369 UTC dates in January 2023 through September 2026. The primary label is the maximum definitive GFZ Kp. A separate sensitivity analysis uses the maximum of the eight SWPC estimates. The two products can disagree on whether the maximum reaches 5.
* At 72 h use the explicit whole-number maximum from the last covering eligible week of the SWPC outlook. Require both the WMO and printed clocks. At every decision prefer a more recent scheduled short trajectory when the slot, printed time and HTTP modification all qualify. Its maximum is a proxy for the maximum of the actual path. These rules are fixed in advance of the comparison. A copy transmitted later retains its printed target dates.
* Compare point errors at each decision and the timing of the first alert. If acting costs `c`, a miss costs one and a hit incurs an additional delay cost of 0, `d/2` or `d` at 72, 48 or 24 h, the decision problem differs from minimizing MAE. The published regions describe eleven specified rules on observed dates. They cannot identify the cost parameters of a user. No policy is trained on these curves.
* Three selected files are common to the two main periods. The shortened panel from 28 January 2026 removes this overlap, and the sign of the last MAE step changes. Keep the full and shortened results together.

## Supplemental daily Ap case

Use the [two-center protocol](../experiments/warnings/dispatch/protocol.md) for 4,746 days from 3 January 2010 through 2022, 1,096 days in 2023–25 and 273 days in 2026. Three successive reports address each target day. At midnight they are 72, 48 and 24 hours before the exclusive end of that day and 48, 24 and 0 hours before its start. At the earlier decision add 15 minutes. The rule admits a timestamp exactly at 23:45 and excludes one exactly at the following midnight. The earlier historical study used a strict 23:45 cutoff. The two conventions differ on 25 May 2019.

The primary service uses a current Australian dispatch, then the matching US report and finally 10 Ap if necessary. The alternative tries an older Australian dispatch for the same day before falling back. Keep the US clock and the [delay model](../experiments/warnings/dispatch/timing.md) explicit. The portable example lets a participant replace the Australian service. Full reconstruction requires the source mailing archives under their published terms.

## Reading the results

* The [table inventory](../experiments/support/benchmark/update-results.json) lists every field, row count, byte count and digest. `outputs/registered` describes linked schedules. `rolling`, `neural`, `entry`, `exceedance` and `replication` describe rolling learners and threshold events. `streams` compares paired feeds. `deadlines` aligns simulated issues to eligible bulletin times where possible.
* `kp` and `kp-2026` keep periods separate. `wire` and `wait` cover duplicate sources and grace. `vintages`, `increment` and `precision` separate versions, new slots and clock resolution. `products` covers index disagreement. `calibration`, `transfer` and `from-jan3` test dated probability recalibration. `concealment` and `influence` measure sensitivity to missing runs and individual revisions. `flare`, `learning`, `shared` and `dispatch` report their named studies.
* `continuity` reports the 51-year test. `decade` extends the daily flare verification. `seven` matches evening and twice-daily Kp paths. `evening` joins flare probabilities across both schedules. `outlook` links weekly peaks and shorter paths. The inventory also includes the masked-path, alternate-version and retrieval experiments. Each has a distinct support.
* Point estimates use all matching observations under the stated support. Descriptive intervals use paired time blocks or complete orbits, with model fits fixed. Repeated windows, rare severe events and shared observations limit precision. An empty interval signals inadequate support under the study rule. Read counts before comparing. Some columns are counts, average losses, integer loss sums or diagnostic differences, so keep their denominators and task names.
* All results are author-run historical analyses. Later comparisons were designed with knowledge of earlier results. Public test labels make independent blind evaluation impossible on these splits. Include the exact commit, source hashes, protocols, eligibility losses and every stated comparison in reports. Do not choose a clock, fallback, label product or evaluation period from its test score.
