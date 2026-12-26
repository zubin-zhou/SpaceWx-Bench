# Inspect, reproduce or add a model

Start at the repository root or extract the [Starter kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip). Use Python 3.11, fresh output directories and local storage for originals and predictions. The [comparison with existing resources](COMPARISON.md) explains why the file links matter.

## Choose one command

| Goal | Command | Read next |
|---|---|---|
| Inspect results without installing packages | `python analysis/tools/benchmark.py tables --out tables` | table3.csv, cells.csv, folds.csv and all_panels.csv |
| Check the paper's main examples | `python analysis/tools/benchmark.py audit --out review` | review/README.md |
| Fit the example development model | `python analysis/tools/benchmark.py enter D7 --out kp` | kp/selection.json and kp/scores |
| Replay one new reliability entry | `python analysis/tools/benchmark.py enter R3 --out trial` | trial/report/summary.csv and witnesses.json |
| List required editions without network access | `python analysis/tools/benchmark.py inputs --json` | Inventory with expected SHA-256 values |

Only **audit** and **enter** in this table need NumPy (`python -m pip install numpy==2.2.6`). All five examples run offline after setup. Tables are assembled from published losses. Audit verifies the calendar, recomputes the R1 version experiment and refits short-history ridge on R2 with direct replay. It reads the existing R1 outage extrema, date resamples and R3 loss breakdown. It does not retrain the full roster. Running the complete eleven-service study separately requires a compiler and a full checkout.

[Input audit](availability.md) · The [fold registry](../resource/registry.csv) gives the exact cutoff for each task. Table 2 spans the first issue through the last target for each task. D4–D7 end in September 2026. D1 ends with the 14 October issue and 17 October target. D2 and D3 end in 2025. Forecast calls include repeated targets.

## Use your own model

Copy [entry.py](entry.py) to my.py. Edit just the relevant function. Run only trusted Python files. The scorer validates the submission but cannot enforce the training history of arbitrary code.

~~~sh
python analysis/tools/benchmark.py enter D5 --model my.py --out development
python analysis/tools/benchmark.py enter R3 --model my.py --out warnings
~~~

* **D1–D7** use `candidates(task)`. Supply named training functions. Each receives a training partition and returns a predictor on unlabeled batches. The framework selects on validation per fold, saves the predictions, then scores. D4, D5 and D7 use the screened inputs. D7 maps to KP. D4–D7 work offline. D1–D3 require a prepared calendar in the full checkout. Scores for those three are per-direction or per-task JSON files.
* **R1–R3** use `fit(task, train, validation)`. Return a function from one CSV row dictionary to a scalar probability (R1, R3) or flux (R2). The wrapper supplies IDs. Use only that row's available fields. The query count includes backups. The three examples compare to Linear, Trend and Latest respectively. Change the opponent with `--reference`. The report may swap the order of a and b. Read its labels before interpreting signs. The replay verifies the attaining lists.
* These interfaces keep different prediction units. R1 pairs D7 leads, R3 uses D5 updates with 1,062 matched training rows and R2 retains 981 complete D6 issues. The simple adapter illustrates the API. It has no official ranking. The alternative [CSV interface](https://github.com/zubin-zhou/SpaceWx-Bench/tree/main/experiments/certify) accepts precomputed predictions.

## Which editions can I obtain?

From a full checkout with the [scalar dependencies](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/docs/ACCESS.md), replace D1 and d1 together for D2 or D3. Fetch itself needs only Python and also works in the kit. It accesses external providers only on explicit request. Check [source terms](../../SOURCES.md) first.

~~~sh
python analysis/tools/benchmark.py fetch --tasks D1 --out private
python analysis/tools/benchmark.py inputs --tasks D1 --d1 private/D1 --local-only --prepare local
python analysis/tools/benchmark.py enter D1 --calendar local/D1 --out wind
~~~

D3 defaults to the bundled Horizons extracts with verified vector hashes. To recover a partial fetch without downloading matched files again, run `python analysis/tools/benchmark.py fetch --tasks D3 --reuse private --out recovered`. It checks existing copies and requests missing annual files. Changed editions stay excluded.

If you already have the files, skip fetch. For all tasks at once, omit `--tasks D1` and provide all three folder flags to inputs. A nonzero fetch exit indicates an incomplete set or error. Inspect private/audit.csv. Exact source files, the verified original prefix of a growing Wind annual file and identical Horizons vector tables are distinguished. Different bytes are discarded. Do not substitute a new edition. With missing inputs you can still check published scores, run the audit or enter D4–D7 and R1–R3. Never upload originals or row predictions.

## What the version experiment measures

[Design](PLAN.md) · [Code](versions.py) · [Calls](results/coverage.csv) · [Scores](results/scores.csv) · [Pair directions](results/directions.csv) · [Date check](results/blocks.csv) · [Shared lists](results/shared.csv)

The test clocks change only which issued Kp forecast the service can use. Scheduled and printed times must both precede or equal the decision. **Archive** also requires the modification timestamp. **Last** deliberately bypasses those rules. It takes the last nonempty scheduled product for each target in the retained two-day bulletin feed, including later updates. It is an invalid retrospective control. It does not read final observed Kp as a predictor.

Use the 2023 training fit, joint 5% validation rule from 2024, 24/48 h forecasts, one timely hit per adjacent positive episode with at least 12 h notice and false hours counted once per bin. Linear, Hinge and Tree are the three bulletin services reconstructed with NumPy. Base uses no bulletin. Issued and archive probabilities must match the saved forecasts to absolute tolerance 1e-10. Results cover the two partial windows only.

| Comparison | Measured change |
|---|---|
| Archive vs issued | No file choice or score changed on 9,648 calls. Archive time does not establish receipt. |
| Last vs issued | 3,017 of 4,824 calls at 24 h and all 4,824 at 48 h use future versions. Coverage increases by 630 calls. |
| Brier loss | Three strict reversals in 12 pair-window comparisons. Two remain on the 9,018 calls with a bulletin under every rule. |
| Timely detection | No strict reversal. One strict comparison becomes a tie. Across windows, Hinge gains four net hits and adds 249 false hours. Lead times under Last are nominal only. |
| Date sensitivity | The same three Brier reversals recur in 407, 216 and 85 of 999 draws respectively. All three paired shift intervals include zero. |

The date check was added after seeing the reversals. It draws circular 27-day blocks of target dates within each window, retains both leads, truncates to the original length and fixes the fitted services. The score gap in blocks.csv is loss A minus loss B. A positive direction in directions.csv means A is better. Reported percentiles are descriptive. The invalid join can alter the comparison. An improvement from leakage is not assured.

In a separate eleven-service analysis the two systems either face individually chosen lists or the same list of missing files, up to 5% of eligible files in two runs. Requiring the same list narrows 89 of 110 timely-hit intervals and raises strict orders from 13 to 28. None of the 28 remains strict in its original direction in 95% of the archived 27-day draws. This experiment holds the forecasts and targets fixed. It does not estimate outage frequency.

## Reading the development table

The wide output has 75 panels. Table 3 selects 13 rows, distinct from the 13 chronological folds. For D4 and D5 the third update has index 2. For D7 the featured lead is 24 h. Column names separate the patch mixer in development.csv from patch attention in tests/deep.csv. Channel is variable attention. LightGBM in Table 3 uses direct predictions. The wide output retains both targets, the plain GRU, its D2 coupling variant, residual MLP and patch attention. The history_ridge column uses exactly the target history available to Bolt and Chronos-2. It is fitted on the training split. The earlier ridge column can use all task inputs. For the matched comparator, select model matched and subset all from model/metrics.csv. Resolve cell source paths relative to experiments/resource. Blank cells have no evaluated model. Do not average ranks across targets or compare a complete service with an observation-only forecast as a pure architecture effect.
