# Run a forecast and check its score

Run from the extracted starter or repository with Python 3.11. The first command needs no packages, internet access or provider data.

~~~sh
python wxbench.py coverage
~~~

On the historical proxy, Bulletin and History each flag **63 timely positive intervals**. They cover **29 and 38 of 104 events**. The 12 gains all last 3–9 hours. There are three losses. [See each event](analysis/decisions/storms.csv) and [compare the rules](analysis/decisions/README.md).

| Goal | Command | What to expect |
|---|---|---|
| Verify the main example from records | python wxbench.py coverage | 29 → 38 events at matched validation use |
| Recompute paired bounds with NumPy | python wxbench.py coverage --solve | +1 to +12 on the observed dates, positive lower bound in 199/999 resamples |
| Fit the D7 reference with NumPy | python wxbench.py run --out ../trial | 0.044440 Brier loss over 4,840 targets |
| [Explore coverage and false hours](analysis/warnings/README.md#explore-the-main-result-offline) | python wxbench.py tradeoff --out ../curve | Open report.html for all allowances and delays |
| [Score your model offline](analysis/warnings/README.md#try-your-model-offline) | python wxbench.py matched --omni --out ../example_omni | Table 5 retrospective inputs, 22 and 21 events for the references |
| [Score a model on the historical proxy](analysis/warnings/README.md) | python wxbench.py matched --study ../study --out ../matched | Prepare the registered proxy inputs once |
| [Test a custom warning service](docs/REPLAY.md) | python wxbench.py storm --out ../warnings | A different calibration and fallback example |

Use NumPy 2.2.6 for scoring. Install it with **python -m pip install numpy==2.2.6**. Only the proxy fit needs the [154 original files and extra packages](analysis/warnings/README.md#prepare-private-inputs-once). Output folders must be new.

[Data card](docs/DATA_CARD.md) · [Provider terms](SOURCES.md) · [Event and Dst evidence](analysis/decisions/README.md)

Use Python 3.11 at the root of the extracted starter or checkout. Give each run a new output path. Keep predictions and local data outside the package.

## Verify a model and replay a shared outage

Choose **one** input source. Use Python 3.11 from the extracted starter or repository. Pick a new output folder outside the package. No command below downloads observations.

| Input | Command | Reference → example (storms / false hours) |
|---|---|---|
| Retrospective OMNI, included with NumPy 2.2.6 installed | python wxbench.py trial --omni --out ../demo | Bulletin 22 / 846 → 23 / 894 |
| Historical proxy, [154 registered files](analysis/history/REBUILD.md) in ../inputs | python wxbench.py trial --source ../inputs --out ../proxy | History 38 / 1077 → 36 / 1818 |

For the proxy run, first install **python -m pip install -r requirements-proxy.txt**. A missing or revised input stops the run. For a new model, reuse the prepared inputs with **python wxbench.py trial --study ../proxy/study --model my_model.py --out ../mine**. Use only trusted model files.

Open **verified.json**. The command scores a Python model, reverses 29,868 predictions and scores them again by CSV ID. Five result files must match. The proxy run also checks that losing the same files in at most four runs per year changes Bulletin versus History from 29 versus 38 to 28 versus 26. Find those file lists in four_run_minima and trace each affected storm in model/changes.csv. Keep the output private. For a single run or an external CSV, use [matched](analysis/warnings/README.md#try-your-model-offline).

## 1. Reproduce D7 on a CPU

~~~sh
python wxbench.py check
python -m pip install numpy==2.2.6
python wxbench.py run --out ../trial
~~~

**check** uses only standard Python. It checks the starter checksums and recalculates summaries from stored results. **run** fits ridge models, selects the penalty on validation data and scores all scheduled calls. Expect a Brier loss of **0.044440** on 4,840 verified 24-hour targets. The other calls stay in the schedule.

Open **../trial/run/primary.csv** for scores and **../trial/receipt.json** for package versions, model and code hashes. To run all offline tasks together, use **python wxbench.py run --tasks D4 D5 D6 D7 --out ../offline**. For [D1–D3](docs/ACCESS.md), add a verified observation cache and the [scalar dependencies](requirements-scalar.txt).

Run **python tests/test_bench.py** for offline regression tests of input checks, training masks, prediction keys and score recovery.

## 2. Bring a model

Choose one route. Use validation data for preprocessing choices, early stopping and model selection. Report external training data, dates and tuning decisions. These are open historical evaluations. The code separates test labels from features and cannot establish training provenance.

**Python adapter.** Copy [examples/example.py](examples/example.py) outside the package. Edit candidates(task) to return a dictionary mapping each name to a function that fits on train and returns predict(batch). Use train.x, train.mask, train.y and train.weight. Return one finite number per row of batch.x. Use probabilities in [0,1] for D4, D5 and D7 and nonnegative flux for D6. The scorer chooses the candidate separately in each fold. Only run Python code you trust.

~~~sh
python wxbench.py run --tasks D7 --model examples/example.py --out ../custom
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

Open **../warnings/overview.html**. This example uses bulletin and lead time, a separate D7 specification with Brier loss **0.044416**. After recalibration it detects 22 of 104 storms with 813 false alarm hours. A primary CSV has one prediction per call. Replaying missing files requires additional predictions for alternative inputs. Use the [linked predictor guide](docs/REPLAY.md) for your own model or option-level CSVs.

[Score details](docs/EVALUATION.md) · [R1–R3 and evidence](analysis/README.md) · [Observation history](analysis/history/README.md) · [Sources and credits](SOURCES.md) · [Reproducibility](docs/RELEASE.md)
