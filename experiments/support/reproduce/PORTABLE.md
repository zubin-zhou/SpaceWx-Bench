# SpaceWx-Bench · Deadline examples

Does the newest forecast arrive before your decision? If it misses, what should replace it? Use the archived forecasts, submit your own or train a probability model on dated examples.

Run commands from the top directory after extracting the ZIP. Python 3.11 and its standard library suffice for the quick examples. The optional numerical audits and the full replay use separate dependencies. There are no downloads, installations, credentials or GPU calls in the standard-library examples. Choose **new** files and output directories. A forecast value is an ASCII decimal of up to 64 characters, including optional sign or exponent. Use binary64 for scoring. Keep the release files unchanged. In the source repository, use the downloaded companion in place of `reference` and skip the ZIP integrity command.

## First result

```sh
python -IBS reproduce/bulletins.py --task D5 --period 2026 --out flare
```

Open `flare/scores.json` and `flare/decisions.csv`. The last update under a five-minute allowance with both product clocks changes 39 of 273 daily probabilities. Its Brier score is about 0.03502. The paired change of about −0.00277 has an interval crossing zero. Inputs to your forecast must be available at its decision time. The decision log includes later arrivals for auditing and must stay outside training and inference.

```sh
python -IBS reproduce/verify_deadlines.py
python -IBS reproduce/check_deadlines.py --tables reference/outputs --out checks
```

The first command verifies packaged files against the checksum list. The second rebuilds all 27 template descriptions, checks fourteen against submission interfaces, exercises invalid inputs and compares 624 values. It writes scratch CSVs including synthetic entries. The 13 remaining templates describe earlier D1–D3 tasks. The ZIP includes all 156 update-study tables in `reference/outputs`. Scoring new D1–D3 point predictions and entry warnings requires observations from the original providers. Annual D2 combinations can be evaluated from summaries alone. The [full repository](https://github.com/ZubinZhou/SpaceWx-Bench) provides the earlier benchmark and all training and retrieval workflows.

## Rebuild 108 tables from this ZIP

The ZIP includes the schedules, numerical source panels, stored model forecasts, reference results and Python code for the D4 and D5 experiments. The full replay needs NumPy and the other packages in the CPU lock. It requires neither an account nor an accelerator. Install once in a clean Python 3.11 environment. Use the Linux x86-64 wheel lock below or replace `linux64` with `win64` on 64-bit Windows.

```sh
python -m pip install --require-hashes --only-binary=:all: -r reproduce/wheels/requirements-c2-linux64.lock
python -B reproduce/verify_updates.py --reference reference --out validation
```

The second command runs offline. It verifies the public forecast files, generates the training and test tables, checks the individual models, recomputes 108 tables covering D4, D5, annual D2 combinations and Kp probability transfer, compares each field, and records the result in `validation/report.json`. The report lists out-of-scope tables. No missing result is substituted from the reference. To refit the bulletin CPU models, repeat with `--refit` and another output directory. The [source repository](https://github.com/ZubinZhou/SpaceWx-Bench) has the provider retrieval scripts and the full 156-table workflow. Leave the ZIP contents unchanged. Do not use `--require-all` with this smaller package.

## Trace an archived correction

```sh
python -IBS experiments/vintages/archive.py --build messages.sqlite
python -IBS experiments/vintages/archive.py --db messages.sqlite --slot 2025-05-31T12:30:00Z --minutes 5 --policy dual --out trace.csv
```

The 2 June midnight Kp forecast in `trace.csv` is 3⅓. A correction to 7⅔ bears a 15:35 timestamp. It cannot enter this decision. The [version guide](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/vintages/README.md) explains the forecast-only SQLite database of 4,243 objects and the replay of four policies. Check how a change in source or backup affects scores while keeping the target fixed.

## Score your own reports

```sh
python -IBS reproduce/schedules.py --list
python -IBS reproduce/bulletins.py --task D4 --period 2026 --template --out kp.csv
python -IBS reproduce/bulletins.py --task D4 --period 2026 --constant 2 --out kp-constant
```

Use `scheduled_utc,target_utc,issued_utc,prediction`. Keep the two key fields. Enter UTC seconds ending in Z, as in `2026-02-01T12:30:00Z`. Enter a Kp value from 0 through 9 or an X1+ probability from 0 through 1. Omit abstentions entirely. Replace `--constant 2` with `--submission kp.csv` and choose another output directory. A posting must be after the preceding scheduled slot and before this target. Single-task submissions allow separately posted cells.

For **one clock per file** submit both tasks together. There are 2,740 rows and 49,284 scheduled cells. Day 1 and day 2 follow the scheduled UTC date. `kp_h03` predicts the Kp bin starting at 03 UTC. Leave cells outside the calendar blank, including day 1 on the first two rows and day 2 on the final two. Leave individual cells blank to abstain. A row without forecasts must have no posting time. The example reports constant values in the morning and skips the evening.

```sh
python -IBS reproduce/paired_bulletins.py --template --out both.csv
python -IBS reproduce/paired_bulletins.py --demo --out morning.csv
python -IBS reproduce/paired_bulletins.py --submission morning.csv --out service
```

See `service/comparisons.csv` for complete services and each task directory for paired direct scores. Negative differences favor A. Each decision chooses the most recent scheduled eligible forecast, then the common fallback of 2 Kp or 0.05 probability. The option `--clock` changes both the reference availability evidence and the decision time for everyone. Paired mode defaults to `header`. The single-task D5 default is `wmo_5`. Specify the same clock to compare the two interfaces.

## Predict peak Kp before a day begins

```sh
python -IBS reproduce/schedules.py --template outlook/peak --out week-peak.csv
python -IBS experiments/outlook/submit.py --demo --out week-demo.csv
python -IBS experiments/outlook/submit.py --submission week-demo.csv --out week-test
python -IBS experiments/outlook/test_submit.py --out week-tests --tables reference/outputs/outlook
```

Use the [submission guide](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/outlook/README.md) to forecast the maximum of eight Kp values for one UTC day. Keep the first three columns unchanged for all submitted forecasts. Omit an entire row to abstain. The 4,107 keys are dated 72, 48 and 24 h before the **start** of each of 1,369 days. A forecast at the cutoff is on time in this task. The demo submits 4 at 72 h, posts 5 a second late at 48 h and misses 24 h. The sequence used is 4, 4, 5. A late forecast cannot change an earlier decision.

`week-test/decisions.csv` traces the service. `week-test/scores.csv` compares it with the archive on both direct and complete support. `week-test/actions.csv` counts alerts and the consequences of waiting. The service falls back to its own eligible older forecast for the same day, then to Kp 3. The historical comparison combines weekly outlooks with eligible shorter-range trajectories. Report both periods and the sensitivity to Kp product and overlapping files.

## Predict the flare probability at 24, 48 and 72 hours

```sh
python -IBS experiments/evening/submit.py --template --out daily.csv
python -IBS experiments/evening/submit.py --demo --out example.csv
python -IBS experiments/evening/submit.py --submission example.csv --out daily
python -IBS experiments/evening/test_submit.py --out daily-tests --tables reference/outputs/evening
```

There are 15,063 keys. For a target day beginning at T, the origins at 24, 48 and 72 hours before its **end** are T, T − 24 h and T − 48 h. Leave the first three fields as supplied. For each forecast enter the latest release time of any information used, its posting time and a probability in [0,1]. Use UTC timestamps with seconds and a final Z. Use `fixed` for an input-independent rule. Omit unsubmitted rows. Training and inference inputs must precede the origin and be available by posting. Post strictly before target start.

A prediction posted exactly at its origin misses that deadline. Look in `daily/decisions.csv`. The example's 48 h forecast is too late at 48 h. The 72 h forecast is used then. At 24 h, the same late report becomes eligible, and the 24 h row is absent. Verify all 15,063 choices and 36 reference scores with the last command. In `daily/scores.csv`, `complete` includes reuse and a final 0.05 fallback. Rows with no paired current forecasts have blank scores. `low_label` and `high_label` bound the effects of unresolved labels. See the scientific tables for sampling intervals. See [what the wire contains](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/evening/curation.md) and [the archived comparison](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/evening/design.md). The twice-daily product has no 72 h forecast on this grid.

## Can one daily number determine a ranking?

```sh
python -IBS experiments/seven/links.py --check reference/checks/links.json
```

This tests links between evening forecasts and both neighboring reports, without labels. With the CPU packages, mask the actual eight Kp forecasts for 5 April 2025 and compare two planetary Ap numbers printed the preceding evening.

```sh
python -B experiments/seven/coherence.py --ap 24 --truth 17 15 13 14 12 11 16 13
python -B experiments/seven/coherence.py --ap 5 --truth 17 15 13 14 12 11 16 13
```

The truth arguments are **Kp thirds**. Relative to a comparator with MAE 33/24 Kp, an Ap forecast of 24 gives no strict ranking, with feasible MAE between 20/24 and 107/24. Ap 5 would force a loss, with feasible MAE between 75/24 and 103/24. The restored forecast's MAE is 23/24. The daily products are not interchangeable. These are [conditional bounds](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/seven/inverse.md) on possible losses. A minimizing path computed from truth is never a forecast. See also [transmissions with the same heading](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/evening/revisions.md).

## Choose how much of the old forecast to keep

```sh
python -IBS experiments/continuity/rules.py half.csv --end 2026 --create half
python -IBS experiments/continuity/test_rules.py
python -B experiments/continuity/report.py reference/forecasts/aggregate annual --submit half.csv --audit annual.json
```

The first two commands use the standard library. The third needs the CPU packages. To enter a policy, set the weights `old` and `mean` on the earlier forecast and its training mean for each year, task and current fallback. Use nonnegative decimals whose sum is at most one. The remainder stays on the current fallback. Replace `fixed` for a learned rule with the most recent validation release, strictly before 5 December 00 UTC of the preceding year. Omitted rules keep the current fallback. The 611 possible entries cover 1980–2026. Neither undeclared training nor the use of future scores can be detected from a timestamp alone.

In `annual/services.csv` compare `user` with `half`. The example agrees throughout their common support. The [annual summaries](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/continuity/audit.md) permit only this class of combinations on recoverable issues. They cannot evaluate arbitrary new forecasts. Do not select weights on these test outcomes. The partial 2026 period ends on 30 September. Its learned policy uses eligible forecasts and labels from earlier years.

## Was it the latest issue?

A late earlier report can enter the service between decisions. Measure what the last bulletin changes by holding the deadline fixed.

```sh
python -IBS reproduce/increment.py --task D4 --period 2026 --clock wmo_0 --ledger --out step
python -IBS reproduce/increment.py --task D4 --period 2026 --clock wmo_1 --ledger --out minute
python -IBS reproduce/check_increment_inputs.py clock-tests.json
```

In `step/effects.csv` read the rows with `old=2,new=3`. The chronological MAE gap is +0.0380 Kp, but the `scheduled` contribution is zero. In `minute` the chronological gap is −0.0067 and the `late` contribution is zero. Repeat with `--submission kp.csv` for a custom D4 service. To reproduce every reference comparison, run `python -IBS reproduce/increment.py --out effects --reference reference`. Read [the four choices](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/vintages/increment.md) before interpreting the two possible orders.

An assignment of times has to be consistent across a file's two days and eight bins per day. Try concealing seconds on the existing records, then recover them.

```sh
python -IBS experiments/vintages/precision.py --out resolution --reference reference
python -IBS experiments/vintages/grouping.py resolution --reference reference
```

Read `resolution/bounds.csv` for the possible range and `resolution/seconds.csv` for what happens when NCEI seconds are restored. The IEM experiment is hypothetical. Neither archive timestamp proves receipt by an end user. See the [precision protocol](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/vintages/precision.md) and [nested checks](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/updates/vintages/grouping.md).

## Try a chronological prediction problem

```sh
python -IBS experiments/learning/snapshots.py inputs
python -IBS experiments/learning/example.py inputs raw.csv
python -IBS experiments/learning/offline.py --submission raw.csv --out my-scores
```

Use `inputs/train.csv` for fitting. This has 52,632 dated rows. A missing event is an unavailable training label. The 43,560 rows of `inputs/test.csv` contain no verifying observations. A prediction for a decision may read only the information in that one row and a model fixed before testing. Do not join to later rows for the same target. The example uses the latest reported number with the historical training rate as fallback. D4 here predicts the probability of Kp ≥ 5. D5 predicts the probability of a day with an X1+ peak. Use `--template` with `example.py` for a blank probability column. Keep all keys in order and enter a probability on every test row.

Check `my-scores/scores.csv` against `reference/outputs/learning/scores.csv`, matching task, period, clock, label source and cycle. The example corresponds to `raw`. Compare actual event rates, Brier scores, clipped log loss and average precision. Report both periods. All verification labels are public. This is a historical test and repeated score inspection can overfit it.

## Combine a model with a bulletin at 24, 48 and 72 hours

```sh
python -IBS experiments/replication/task.py --build --reference reference --out views
python -IBS experiments/replication/example.py --views views --reference reference --out combined.csv
python -IBS experiments/replication/task.py --submission combined.csv --out combined-scores
python -IBS experiments/replication/test_task.py --reference reference --out combined-check
```

These commands reproduce an [issued-bin probability comparison](../../replication/README.md) with the standard library. Use one view at a time, for instance `views/header/24`. Train on 2023–24, then predict each test row in order, under the same information rule. Each file covers one lead and one clock. The full submission has 43,416 keys. Look for 36 rows in `combined-scores/scores.csv`. On the full 2026 printed-time calendar at 24 h the joint example has Brier score 0.03497 on 2,176 issues. There is no paired bulletin at 72 h.

## Replay paired solar wind histories without labels

```sh
python -IBS experiments/streams/recover.py --tables reference/outputs --out recovery
python -IBS experiments/streams/submit.py --template --out two-feeds.csv
```

Inspect `recovery/counts.csv`. In `test_a`, a missing +24 h update can use a strict older prediction on 2,545 MagNet decisions or 970 OMNI2 decisions. Only 294 are in both sets. `recovery/shifts.csv` compares the intersection with all 8,487 circular shifts on this segment. Their mean is 290.87. Shifts apply to decision indicators, never to observations. The descriptive quantiles use nearest ranks. The script checks 72 set comparisons and writes a source for each feed and aligned decision. A source of 0 means immediate fallback. At +72 h no earlier update exists.

For your own model, read [the paired protocol](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/streams/protocol.md). Fill every `M45` and `O` cell with a Dst forecast in nT, including fallback values for incomplete histories. Preserve all 58,959 keys in order. Validate the completed file with `python -IBS experiments/streams/submit.py --submission two-feeds.csv`. Add `--submission two-feeds.csv` to the first command with a **new** directory to trace your decisions. Full scoring requires the provider archives and study dependencies in the [reconstruction guide](UPDATES.md).

## Distinguish entry warnings from positive windows

```sh
python -IBS experiments/entry/alerts.py --era recent --template --out warnings.csv
python -IBS experiments/entry/test_input.py --out warning-tests
```

The [entry protocol](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/entry/protocol.md) asks for complete probability streams. A 24 h end lead predicts the interval starting now. Use the issue time on each row and keep validation and test rows in order. The second command checks boundary cases, false-alarm calibration, cooldown and 24 rejection cases without observations. See `reference/outputs/entry/services.csv` for window Brier scores, distinct hits and false alarms.

With the verified OMNI2 cache from the [reconstruction guide](UPDATES.md), run `python -IBS experiments/entry/alerts.py --era recent --cache CACHE --submission warnings.csv --out warned`. This scorer opens the validation year, writes dated test decisions and a receipt, then verifies using the remaining years. The supplied file and its history remain the participant's responsibility. Choose among `early`, `historical` and `recent`.

## Try your own daily Ap service

```sh
python -IBS experiments/dispatch/submit.py --template --out ap.csv
python -IBS experiments/dispatch/submit.py --constant 10 --out ap-example
```

Enter a single UTC posting time for all submitted targets of each nominal date and a daily Ap forecast from 0 through 400. Omit missing rows. Replace `--constant 10` with `--submission ap.csv` to score. Use `ap-example/scores.csv` to compare going directly to the current US report with trying your older forecast first. The two deadlines are at or before 23:45 and strictly before the following midnight. The third-day decision is a no-reuse control. This example uses no Australian dispatch.

## Test a ranking under missing files

```sh
python -IBS benchmark/archive_bounds.py examples/archive-timing/example.json --budget 1 --out common.json
python -IBS benchmark/archive_bounds.py examples/archive-timing/example.json --budget 1 --separate-clocks --out separate.json
python -IBS reproduce/check_archive_bounds.py synthetic.json
```

In the toy calendar, the signs `[1,-1]` can coexist only with separate clocks. Each certificate is a hypothetical completion. Read [the solver guide](../examples/archive-timing/README.md). With NumPy installed, `python -B reproduce/joint.py --out joint --reference reference` regenerates the three real-data stress tables, reroutes all feasible examples and checks the lower bounds. This command performs no learning.

See [study definitions](../../../docs/UPDATES.md) and [source terms](../../../docs/UPDATE-SOURCES.md). Report the clock, input vintages, training cutoff, fallback, coverage and denominators alongside scores. All tables describe historical scenarios and carry no promise of live availability.
