# D2 · Which observation should a forecaster update?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

You can update **one** input stream before the next forecast. One option gives the last day of the Dst index (D). The other gives four solar wind variables (W). The service must use that choice for all four forecasts. Their needs conflict. In a 48→24 h update, the trees favor W for new disturbances and D for having any disturbed hour. Both use the same threshold and the same dates.

This track supplies a decision dataset, a forecasting experiment and a test of how forecasts respond to missing inputs. [Results and counterexamples](evidence.md) · [Array and CSV guide](format.md) · [Data and credits](sources.md) · [Frozen models and raw replay](raw.md)

**Limit on use.** The forecasts are historical simulations. Hourly bins and outcome windows respect the stated clocks. Processed indices and time-shifted measurements can depend on later processing or observations. Exact historical releases are unknown. A historical key alone cannot certify what was available in real time. The data are for research.

## Play one season at a time

Run from the repository or extracted kit root with Python 3.11. Each command that writes results expects a new destination. The example uses only the standard library and no network.

~~~sh
python -IBS experiments/refresh/play.py example
~~~

The included player receives 47 successive histories, then the scorer prints four losses for 1980–2025. Look for 133,312 targets at 48→24 h with Dst RMSE about 18.765 nT. Inspect `example/decisions.csv` and `example/evaluation/scores.csv`. The last nine months of data, January–September 2026, are always scored separately. The starter uses the previous five years, with a cutoff in the last one, to minimize its largest relative excess over the better fixed choice on each task.

Copy [starter.py](starter.py) to `my_rule.py` outside this directory and replace `choose`. For instance, to try equal odds, return `0.5`. Then run

~~~sh
python -IBS experiments/refresh/play.py test --player my_rule.py
~~~

- Each call receives a JSON object on standard input. `keys` lists ordered quadruples `[old, new, learner, complete]`. The three horizon pairs are 72→48, 48→24 and 72→24 hours. The models are tree, linear and attention. A complete old history has all 120 values. No prospective coverage is shown.
- `history` contains the decision year, exclusive cutoff, last eligible verification time, column names and prior outcomes represented as loss sums. For each key, task, previous year, 28-day block and split at the 5 December cutoff, `n` is the count. `base,D,W` are **sums of squared errors**. Pool sums and counts separately.
- Return a single JSON object with the integer `year` and a list named `p_D` of 18 decimal strings in key order. Each gives the probability of taking D, with at most 24 decimal places. A draw chooses a whole bundle. Score its expected squared loss, then take the square root for continuous targets. Interpolating predictions would require access to both bundles.
- Each year runs a fresh Python process with `-IBS` and a 120 second timeout. Run only code you trust. A working directory and isolated Python imports do not restrict system access. The data and results are public. A compliant algorithm uses only its current input and its own fixed constants. Publish the code and explain any prior exposure to scores.

For a language-independent entry, start with a fixed-probability CSV. Keep all 846 keys. Set `through_utc` to `fixed` for a prespecified, data-independent rule or declare the latest information used in `YYYY-MM-DDTHH:MM:SSZ` format, strictly before 5 December 00 UTC of the preceding year. Use the annual views command for the exact training data. The parser checks the declaration. It cannot verify honesty.

~~~sh
python -IBS experiments/refresh/acquire.py training experiments/refresh/data/panel prior
python -IBS experiments/refresh/submit.py create equal.csv --rule equal
python -IBS experiments/refresh/submit.py score experiments/refresh/data/panel equal.csv equal-scores
~~~

## Estimate differences and uncertainty

The following commands use NumPy and threadpoolctl. Run `compare.py` to see where your rule gains or loses in physical units and Brier score. Run `frontier.py` for the worst relative excess across tasks. Both accept the same submission CSV, including the one produced by `play.py`.

~~~sh
python -m pip install --require-hashes --no-deps --only-binary :all: -r experiments/refresh/requirements.txt
python -B experiments/refresh/compare.py example/decisions.csv comparisons
python -B experiments/refresh/frontier.py criterion --submission example/decisions.csv
~~~

The task definition and validation rule are in [choice.md](choice.md). The additional [worst excess criterion](frontier.md) was designed after inspecting the scores. Report all four native scores too. Positive margins can coexist with errors worse than W on Kp or worse than D on the probability of any disturbance.

## Reproduce the experiments

~~~sh
python -IBS experiments/refresh/replay.py quick --demo
python -B experiments/refresh/replay.py full --strict
~~~

`--demo` checks file integrity, the starter, malformed entries and chronological histories without third-party libraries. Full replay builds 32 CSV files and seven receipts in `full/tables`, checks 312,166 table rows and 846 decisions with separate code, and regrades the starter as an ordinary submission. The 313,012 records are analytical results, many on the same outcomes. `--strict` additionally requires reference bytes. Without it, inspect `different_bytes` in `full/report.json` for discrepancies after the numerical checks.

| Directory under `full/tables` | Question and design | Read first |
|---|---|---|
| `metrics` | [Which history helps?](protocol.md) | `scores.csv`, `differences.csv`, `joint.csv` |
| `policies` | [Can prior performance guide the choice?](choice.md) | `comparisons.csv`, `reference.csv` |
| `frontier` | [How much does sharing cost?](frontier.md) | `margins.csv`, `components.csv` |
| `diagnostics` | [Why do the event rankings differ?](diagnostics.md) | `nesting.csv`, `recent.csv` |
| `resilience` | [What happens after imposing earlier gaps?](resilience.md) | `scores.csv`, `changes.csv` |
| `transfer` | [What happens on another wind archive?](transfer.md) | `schedule.csv`, `coverage.csv`, `paths.csv` |
| `families` | [Does the effect persist across learners?](learners.md) | `joint.csv`, `variance.csv` |

The participant task fixes the forecast models. [Enter a new forecaster](entry.md) for one-at-a-time evaluation. For your own histories, use [forecast.py](forecast.py) with the numeric parameters. To inspect issue-level model inputs, train new forecasts or rebuild the data from pinned provider archives, follow [raw.md](raw.md). The decision and scoring paths above work without those archives.
