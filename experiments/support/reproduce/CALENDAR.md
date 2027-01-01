# Evaluate SpaceWx-Bench on fixed issue calendars

Start with all eligible forecast times. Keep a row even if the model abstains or the instrument never measures the target. Report how often each method issued a forecast, its error on shared cases and its error with an explicit fallback.

One run covers three datasets and four targets. D3 names give the training spacecraft first and the test spacecraft second. Each task link opens an empty submission template.

| Dataset and target | Task | Lead | Scheduled | Measured | Passed old input rule | Original roster |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| D1 Wind magnetic field magnitude (nT) | [wind-field-grid](../benchmark/origins/wind-field-grid.csv) | 72 h | 692 | 671 | 500 | 491 |
| D2 Dst index (nT) | [dst-grid](../benchmark/origins/dst-grid.csv) | 24 h | 8,760 | 8,760 | 8,055 | 8,055 |
| D3 Solar Orbiter radial speed (km/s) | [psp-to-solo-grid](../benchmark/origins/psp-to-solo-grid.csv) | 24 h | 522 | 419 | 443 | 443 |
| D3 Parker Solar Probe radial speed (km/s) | [solo-to-psp-grid](../benchmark/origins/solo-to-psp-grid.csv) | 24 h | 818 | 349 | 268 | 268 |

The D1 release also required a measured target. Nine of its 500 complete histories lack one. The D3 rosters include unmeasured targets, with 381 and 224 measured under the old rule. 

For the complete cross-platform study, including the historical folds, see the [CPU replay](VERIFY.md). The commands below cover only the primary calendars.

## Rebuild and check

Run from the repository root. Set up [one Python 3.11 environment](VERIFY.md#1-install-one-cpu-environment-and-run) using the installation lines for your platform. Replace `PY311` with the environment's executable. Use fresh output paths. To learn a model after this step, see the [training example](../examples/fit/README.md).

```sh
PY311 -B reproduce/run_calendar.py replay --run .replay/calendar
PY311 -B reproduce/check_calendar.py --run .replay/calendar --out .replay/calendar-check.json
```

The replay verifies the fixed calendar input, reconstructs the calendars, checks the eight study prediction files and scores five policy comparisons. Default downloads use the release manifest and [provider archives](../../../SOURCES.md). The files include 219 Wind files, 14 COHOWeb annual files, two JPL Horizons vector tables and 16 OMNI2 annual files for 2010–2025. Source revisions or different numerical results can stop verification. Preserve matching inputs.

For an offline replay, point the following placeholders to your exact cached files. The spacecraft folder must include its receipt files. Omit any source option to use that source's downloader.

```sh
PY311 -B reproduce/run_calendar.py replay --run .replay/offline --kit CORE_ZIP --wind WIND_DIR --spacecraft SPACECRAFT_DIR --omni OMNI_DIR
```

`--cache DIR` changes the Wind and spacecraft download location from `.replay/observations`, with subdirectories `wind` and `spacecraft`. The core ZIP goes under `RUN/artifacts`, the extracted kit under `RUN/kit` and OMNI2 under `RUN/dst-grid/source/omni`.

To regenerate the tables without rebuilding inputs, use **one** of the following commands. The second accepts the existing [D1 and D3](../benchmark/issue_grid/README.md) and [D2](../benchmark/dst_grid/README.md) replay directories.

```sh
PY311 -B reproduce/run_calendar.py summary --run .replay/calendar --out .replay/tables
PY311 -B reproduce/run_calendar.py summary --input-grid .replay/calendar/input-grid --dst-grid .replay/calendar/dst-grid --out .replay/tables-again
```

## Run one dataset

To focus on one dataset, use the same [locked Python environment](VERIFY.md#1-install-one-cpu-environment-and-run). You can skip the full replay. This example trains and evaluates both D3 directions. Replace `D3` and the output folder throughout to try D1 or D2.

```sh
PY311 -B reproduce/run_calendar.py replay --dataset D3 --example --run .replay/d3
PY311 -B reproduce/check_calendar.py --dataset D3 --run .replay/d3 --out .replay/d3-check.json
PY311 -B reproduce/dataset_catalog.py --dataset D3 --calendar .replay/d3 --folds .replay/d3/folds
```

| Selection | Required archive data | Local files for an offline run |
| --- | --- | --- |
| D1 | Wind and the core kit | `--wind WIND_DIR --kit CORE_ZIP` |
| D2 | OMNI2 and the core kit | `--omni OMNI_DIR --kit CORE_ZIP` |
| D3 | COHOWeb and two Horizons tables | `--spacecraft SPACECRAFT_DIR` with the matching receipts |

The calendar input and the two primary mission vectors are supplied locally. Provider data may still be required for training.

`RUN/summary.csv` gives the reference comparisons. With `--example`, inspect `RUN/folds`, `RUN/fitted/TASK.csv`, `RUN/fitted/scores/TASK.json` and `RUN/example.json` for fits and scores against the strict baselines. For example, rescore the Solar Orbiter submission from the first command with

```sh
PY311 -B reproduce/run_calendar.py score --run .replay/d3 --task psp-to-solo-grid --csv .replay/d3/fitted/psp-to-solo-grid.csv --partial --out .replay/solar-orbiter.json
```

The data guide explains inputs, missingness and timing. The [training example](../examples/fit/README.md) shows where to substitute your own model. If you also ran the full paper replay in the **same environment**, use the following optional test. It checks the fold archives, example predictions and scores, and rebuilds the six-hour median independently.

```sh
PY311 -B reproduce/check_dataset.py --run .replay/d3 --full .replay/audit --out .replay/d3-comparison.json
```

## Submit a forecast

Use the task template above with the exact UTF-8 CSV header `issue_utc,target_utc,prediction`. Preserve both UTC timestamps. Give a finite prediction in the target unit for each issued row. Omit the entire row to abstain. A partial single submission needs `--partial`. A two-model comparison accepts partial submissions directly.

Generate a three-hour Dst mean from forecast-time inputs and score it against the strict tree. Substitute your own CSV and task to use the same command for any target.

```sh
PY311 -B benchmark/dst_grid/example.py --inputs .replay/calendar/dst-grid/inputs --out .replay/mean.csv
PY311 -B reproduce/run_calendar.py score --run .replay/calendar --task dst-grid --csv .replay/mean.csv --out .replay/mean.json
```

These examples compare two submitted files. The first changes the D1 fallback and the second uses the default D3 fallback.

```sh
PY311 -B reproduce/run_calendar.py compare --run .replay/calendar --task wind-field-grid --a .replay/calendar/input-grid/d1/filled.csv --b .replay/calendar/input-grid/d1/strict.csv --fallback field-ridge --out .replay/wind.json
PY311 -B reproduce/run_calendar.py compare --run .replay/calendar --task solo-to-psp-grid --a .replay/calendar/input-grid/d3/psp-relaxed_ar_kms.csv --b .replay/calendar/input-grid/d3/psp-ar_kms.csv --out .replay/psp.json
```

Use the following inputs under the run directory. For issue time *t*, the latest observation bin starts at *t* − 2 h. Respect the task's training cutoff and use only information available by issuance. Keep later rows, target values, verification masks, event membership and scoring ledgers out of the model. Public retrospective data cannot establish when observations reached an operational forecaster.

| Dataset | Input files |
| --- | --- |
| D1 | `input-grid/d1/features.csv` contains 24 lags of four Wind quantities. |
| D2 | `dst-grid/inputs/` contains `issues.csv`, `features_warmup.csv` and `features.csv`. Build 24-hour histories in time order. |
| D3 | `input-grid/d3/solo-features.csv` and `psp-features.csv` give the target orbit, radius, valid counts and 24 speed lags. |

## Read the results

`replay` and `summary` write `summary.csv`, `summary.json` and individual reports in `comparisons/`. Each `score` or `compare` output preserves the detailed task report and adds `calendar_summary`. The study uses the following methods. Single submissions replace A and use the strict method as B.

| Dataset | Study A | Study B | Default fallback for either method |
| --- | --- | --- | --- |
| D1 | Ridge96 with training feature means for missing inputs | Same model on complete histories | `persistence` uses the latest field or the training target mean if missing |
| D2 | Tree with native missing-value routing | Same tree on complete histories | `persistence` uses Dst at *t* − 2 h |
| D3 | Source-trained autoregression whenever the latest speed exists | Same model under the original history rule | `fixed-400` uses 400 km/s |

The fifth row tests a D1 sensitivity. The `field-ridge` fallback uses 24 magnetic field lags when complete and persistence otherwise. A stronger fallback reduces the observed D1 policy difference from −0.340 to −0.007 nT.

* **Coverage.** `issued_a` counts all A forecasts. `verified_a` counts the subset with measurements. The same definitions apply to B. `common_verified` is the overlap with measured targets. An empty overlap has no paired RMSE.
* **Policy.** Missing predictions receive the same fallback rule on both sides. Missing targets stay unknown. `policy_delta` is A minus B in RMSE on measured targets. Negative values favor A. Compare models within each row. Keep targets, directions and units separate.
* **Sampling.** `lower95` and `upper95` are pointwise paired intervals. D1 and D2 weight issues equally and resample within year, with 2,000 draws of 27-day blocks and 4,000 draws of circular 28-day blocks respectively. D3 weights each target orbit equally in mean squared error before taking the square root and resamples whole orbits 10,000 times.
* **Missing D3 outcomes.** `d3_full_mse_lower` and `d3_full_mse_upper` bound A minus B in **MSE** in (km/s)² on the fixed calendar. Both predictions face the same unknown speed in [125, 1000] km/s. If the range spans zero the ranking remains unresolved under this assumption. These bounds concern missing observations. The paired intervals concern sampling variability.

`check_calendar.py` independently recomputes counts, point scores and D3 bounds from the replay ledgers. It compares intervals to the task study outputs, exercises all four single and paired interfaces and checks rejection of missing partial flags and incompatible fallback rules. The task-specific checks in the linked guides cover source reconstruction and additional validation cases.

## When submissions never overlap

Suppose two models cover alternate issues. Each has measured errors of its own, but there is no paired estimate. The scorer should return `common_verified = 0` and `null` for both common RMSEs. Two complete services can still be compared if you name the backup. Missing measurements remain unknown.

After a full primary calendar replay, run this check locally. Use `.replay/audit/calendar` in place of `.replay/calendar` after the paper replay.

```sh
PY311 -B reproduce/check_disjoint.py --run .replay/calendar --out .replay/disjoint.json
```

The [test](check_disjoint.py) uses only the order of the empty templates to generate artificial predictions. It checks four directions with 32 calls to `compare`, `policies`, `absolute` and `winners`. It swaps the entries, tries identical entries and checks the scores of services filled explicitly against the scorer's own fallback calculation. D3 also checks the bounds after swapping the entries. The forecasts and the D1 cap of 100 nT are test inputs. No skill claim is attached to them.

## Compare fallback rules and model coverage

Use the [robustness guide](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/coverage/coverage-robustness/README.md) after replay to reproduce the full policy and model tables. The extended scorer accepts an additional complete fallback CSV and decomposes the measured loss across four issuance groups. Try the [input-only example](../examples/calendar-external/README.md) for four new submissions, cutoff checks and public scoring.

## Compare two fallbacks or several entries

Run the [complete CPU workflow](VERIFY.md) first for the file names below. Replace `PY311` with your interpreter path. A user submission has header `issue_utc,target_utc,prediction`. Use a finite prediction for every submitted row and **omit** issue rows on which the method abstains. Keep the header even if every prediction is missing. The roster is maintained by the evaluator. The issue and target pair must exactly match an eligible UTC pair.

```sh
PY311 -B reproduce/run_calendar.py policies --run .replay/audit/calendar --task dst-grid --a .replay/audit/calendar/dst-grid/examples/native_tree.csv --b .replay/audit/calendar/dst-grid/examples/strict_tree.csv --alternate .replay/audit/dst-ridge/ridge.csv --out .replay/dst-policies.json
PY311 -B reproduce/run_calendar.py winners --run .replay/audit/calendar --task solo-to-psp-grid --entry R .replay/audit/calendar/input-grid/d3/psp-relaxed_ar_kms.csv --entry S .replay/audit/calendar/input-grid/d3/psp-ar_kms.csv --entry M .replay/audit/study/psp-median12.csv --near-first --out .replay/psp-winners.json
```

* `policies` compares two files. It reports measured common scores, each fallback policy, a paired change interval and loss by issuance group. A supplied `--alternate` must be a complete, issue-aligned forecast file generated without future information. For D1 read the nonnegative-outcome sensitivity. For D3 inspect the shared observations and winner sets across pairs of fallback rules.
* `winners` accepts two or more `--entry NAME FILE` arguments with unique names. It reports the common measured sample across all entries, measured service scores, possible and guaranteed first places and worst-case regret. D3 uses [125,1000] km/s, 400 and last-then-400. D2 has complete verification and reports persistence by default. D1 requires an explicit `--wind-cap U` in nT for unknown field magnitudes in [0,U] and uses persistence and training target mean. For any dataset `--alternate` gives the second rule. Choose before scoring. These are sensitivity bounds, with no sampling intervals implied.
* Use `--near-first` for [simultaneous tolerances](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/time-transfer/near-first.md) across two rules. Inspect `ranking.joint` and the `near_first` fields. The MSE bracket has squared units. The RMSE lower and upper bounds are in the forecast unit. D2 needs an explicit `--alternate` for this option.
* For the PSP example all three entries can finish first under either rule. Strict AR (S) cannot finish first under **both** on the same completion. For S/S the smallest required RMSE tolerance lies between 0.228 and 0.234 km/s. See [the method and small runnable examples](../examples/shared-verification/README.md).

The scorer can validate clock keys, coverage and arithmetic. To compare a new model, also publish its cutoff, input fields, fitting protocol and how it reacts to absent inputs. Keep these decisions independent of the score. See the [feature-only example](../examples/calendar-external/README.md) for a reproducible baseline.

### Read the numerical margins

A proposed winner must beat every rival. The reported margin is the largest attainable value of the smallest rival-minus-candidate MSE difference. For a joint nomination, both backup policies use the same unknown outcomes. The units are squared forecast units.

`primal` evaluates a feasible completion. `dual` evaluates the bound from its mixture of comparisons. Roundoff can reverse their last digits. `lower` and `upper` give the same two values in ascending order. They report numerical agreement, with no statistical confidence level. The solver rejects discrepancies above `1e-6`. A strict win is feasible only when both values exceed `1e-9`, infeasible when both are at or below it, and ambiguous otherwise. Earlier receipts stored the raw primal and dual values directly under `lower` and `upper`. The decision rule is unchanged.

## Prioritize missing verifications

To plan a verification audit, add `--review-hours K` to `winners`. For example, the following command asks which five hidden PSP outcomes would most reduce the sum of the six gap widths. These files are available after the [CPU replay](VERIFY.md).

```sh
PY311 -B reproduce/run_calendar.py winners --run .replay/audit/calendar --task solo-to-psp-grid --entry R .replay/audit/calendar/input-grid/d3/psp-relaxed_ar_kms.csv --entry S .replay/audit/calendar/input-grid/d3/psp-ar_kms.csv --entry M .replay/audit/study/psp-median12.csv --review-hours 5 --out .replay/psp-review.json
```

`review.mse` and `review.mae` list the target UTC times, the width each would remove and the fraction removed together. All pairs of entries within each fallback contribute. MSE uses the stated outcome interval and MAE allows any real value. Weighting is fixed on the full schedule. The selected targets need not change the winner.

For this example 469 targets have no accepted verification. Only 103 can change a gap. The first five account for 21.34% of summed widths. If a requested budget exceeds the number of informative targets, additional zero-width entries have no value. A complete calendar such as D2 returns an empty list. A zero initial width returns a null fraction. The [study](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/time-transfer/review/README.md) tests this rule with known values hidden from the selection step.

Add `--review-decision` to the same command to ask whether **one** reading could make both policy winners certain under squared loss. The `one_verification` object reports the status and existing guarantees. For each potentially decisive target it gives the strict winner intervals in physical units, including endpoint flags. Their lengths and counts of visible readings are reference measures. They do not imply an archive can supply the reading. The PSP example has 469 unknowns and returns `impossible_with_one`. See the [offline example](../examples/shared-verification/README.md#which-one-could-settle-both-rankings) and [all three tasks](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/review-intervals/README.md). Use one row per physical target, two policies, and an interval that contains the observed values.

`suggested` gives rule-specific target times. `could_settle` marks whether any in-range value at the selected target would suffice. A width or control rule can choose a target with no deciding value even if a different target has one. Length and empirical mass optimize the joint decision. The [comparison controls](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/review-intervals/controls/README.md) report `unresolved_width`, `median_margin` and `separate_length`. Without visible readings, empirical and median suggestions are omitted. An estimated median is never substituted for a missing outcome.

## Compare absolute errors

For the same prediction pair, use `absolute` to get direct and service MAE plus full-schedule marginal ranges. This example uses the published Wind control.

```sh
PY311 -B reproduce/run_calendar.py absolute --run .replay/calendar --task wind-field-grid --a .replay/calendar/input-grid/d1/filled.csv --b .replay/calendar/input-grid/d1/strict.csv --out .replay/wind-absolute.json
```

Each policy has `measured`, `unrestricted` and `restricted` entries. The unrestricted MAE range needs no cap on missing observations. The optional sensitivity uses nonnegative field magnitudes on D1 and 125 to 1,000 km/s on D3. D2 has complete verification. A winner `?` means that no strict sign is guaranteed, including a possible tie. Use `--alternate` to include a complete fallback. The MAE ranges are for each comparison separately. The joint ranking command uses squared loss. Method and reanalysis

## Verify joint rankings offline

The [two-outcome test](check_geometry.py) needs only Python 3.11 with NumPy and SciPy. From the repository root run

```sh
python -B reproduce/check_geometry.py --out geometry.json
```

Use a fresh output path or omit `--out`. The test does not download data. It generates 384 small cases from a fixed seed, with three or four entries and two missing physical observations. Half of the cases use the same observation in two rows. Examples include ties, zero-weight rows and identical backup policies.

For any candidate pair of winners, compute the squared losses at the four corners of the outcome box. Each rival-minus-candidate loss difference defines a plane. The smallest difference is piecewise linear, so its maximum occurs at a corner, a crossover on an edge or an intersection of three planes. The check enumerates these points with exact fractions and compares the margin with both bounds from the numerical solver. A zero margin permits no strict joint win.

The same cases test two-model rankings, the MAE endpoints and the upper RMSE bound obtained from the solver’s example completions. For schedules with distinct keys, the test also checks the open and closed endpoints of the intervals for a single reading. It substitutes each integer reading into the losses and varies the remaining missing observation over its endpoints. These are synthetic correctness checks. Their counts do not measure how frequently rankings change in the archives.
