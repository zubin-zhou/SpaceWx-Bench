# Run a forecast and check its score

[Matched-use warnings and Dst controls](analysis/decisions/README.md) · Run **python analysis/decisions/check.py** to verify the event counts offline.

Use Python 3.11 at the root of the extracted starter or checkout. Give each run a new output path. Keep predictions and local data outside the package.

## 1. Reproduce D7 on a CPU

~~~sh
python wxbench.py check
python -m pip install numpy==2.2.6
python wxbench.py run --out ../trial
~~~

**check** uses only standard Python. It checks the starter checksums and recalculates summaries from stored results. **run** fits ridge models, selects the penalty on validation data and scores all scheduled calls. Expect a Brier loss of **0.044440** on 4,840 verified 24-hour targets. The other calls stay in the schedule.

Open **../trial/run/primary.csv** for scores and **../trial/receipt.json** for package versions, model and code hashes. To run all offline tasks together, use **python wxbench.py run --tasks D4 D5 D6 D7 --out ../offline**. For [D1–D3](docs/ACCESS.md), add a verified observation cache and the [scalar dependencies](requirements-scalar.txt).

Run **python test_bench.py** for offline regression tests of input checks, training masks, prediction keys and score recovery.

## 2. Bring a model

Choose one route. Use validation data for preprocessing choices, early stopping and model selection. Report external training data, dates and tuning decisions. These are open historical evaluations. The code separates test labels from features and cannot establish training provenance.

**Python adapter.** Copy [example.py](example.py) outside the package. Edit candidates(task) to return a dictionary mapping each name to a function that fits on train and returns predict(batch). Use train.x, train.mask, train.y and train.weight. Return one finite number per row of batch.x. Use probabilities in [0,1] for D4, D5 and D7 and nonnegative flux for D6. The scorer chooses the candidate separately in each fold. Only run Python code you trust.

~~~sh
python wxbench.py run --tasks D7 --model example.py --out ../custom
~~~

**Arrays or CSV.** For external tools, export the same screened inputs that the adapter receives. Use **--format csv** for text tables. In Python, iterate over **wxbench.splits("D7")** after importing wxbench.

~~~sh
python wxbench.py export --tasks D7 --out ../features
python wxbench.py score D7 --csv ../trial/run/D7/calls.csv --out ../rescored
~~~

The second command checks the reference predictions from step 1. Expect the same loss. For your own submission, fill prediction in each fold's calls.csv in test row order. Combine folds by call_id using the task's template.csv. Replace the path after **--csv** with your completed file. Preserve every row, including repeated target times. Use **--calendars ../scalar/calendars** for export and scoring on rebuilt tasks.

The NPZ files include feature names, finite-value masks and row times. Only train and val include labels and weights. D4, D5 and D7 screen 80, 10 and 15 training cells. D4 and D5 also hold the clock feature at zero. The [data card](docs/DATA_CARD.md) explains schedules, transfer directions and primary subsets.

## 3. Follow a predictor into warnings

~~~sh
python wxbench.py storm --out ../warnings
~~~

Open **../warnings/overview.html**. This example uses bulletin and lead time, a separate D7 specification with Brier loss **0.044416**. After recalibration it detects 22 of 104 storms with 813 false alarm hours. A primary CSV has one prediction per call. Replaying missing files requires additional predictions for alternative inputs. Use the [linked predictor guide](REPLAY.md) for your own model or option-level CSVs.

[Score details](EVALUATION.md) · [R1–R3 and evidence](analysis/README.md) · [Observation history](analysis/history/README.md) · [Sources and credits](SOURCES.md) · [Reproducibility](docs/RELEASE.md)
