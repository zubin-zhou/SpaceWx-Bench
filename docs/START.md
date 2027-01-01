# Command reference and supporting workflows

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

**Replay IDs.** R1 pairs D7 storm alerts, R2 replays D6 radio flux and R3 replays D5 flare days. The stable protocol codes are T1, T3 and T2, respectively. Use the [migration table](TASKS.md#commands-and-compatibility) for older results.

For grouped studies, [prepare the original study paths](../experiments/README.md#run-a-supporting-study) before running historical commands. The [main CLI](START-HERE.md) runs directly in the checkout.

For the paper, start with the [offline walkthrough](START-HERE.md) or [evidence by table and figure](../paper/README.md#locate-the-evidence). The studies below can use different calendars, model names and thresholds.

[Use one predictor for D7 and R1](REPLAY.md) · [Verify the observation-history study](../analysis/history/README.md) · [Primary scores, paired intervals and warning policies](../analysis/README.md)

Run **python analysis/history/check.py** from the checkout root for the history and shared-outage results. Use **python analysis/audit.py** for the reference scores, **python analysis/audit.py intervals** for the paired comparisons and **python analysis/audit.py warnings --out ../warnings** for the original warning services. The [access guide](ACCESS.md) covers the 249 provider files and two preserved JPL tables needed to prepare D1–D3.

To check the coverage and archive examples, open [Evidence.html](reports/Evidence.html) locally or run python experiments/comparisons/evidence.py from the checkout or python evidence.py from the extracted starter. For training from provider data see the [Dst reproduction guide](../experiments/comparisons/external/README.md). These checks use different inputs.

[External coverage and latency checks](../experiments/comparisons/external/README.md) · [Audit model and input gains](../experiments/comparisons/README.md) · [Compare warning services](reports/Explore.html) · [Rebuild the paper results](../experiments/findings/README.md) · [Use your own model](START-HERE.md)

[Run the starter](START-HERE.md) · [Notebook](../examples/walkthrough.ipynb) · [Versions and credit](RELEASE.md) · [Paper and reproduction map](../paper/README.md) · [Historical checks](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/coverage/atlas/README.md)

[Paper and figure sources](../paper/README.md) · [Data card](DATA_CARD.md) · [Event cases and validation](../experiments/validation/README.md) · Use `python analysis/tools/benchmark.py validate --out checks` with Python 3.11 and NumPy 2.2.6.

[Single-command examples for D1–D7 and R1–R3](../experiments/value/README.md) · [Resource comparison](../experiments/value/COMPARISON.md)

Run `python analysis/tools/benchmark.py tables --out tables` with Python alone. With NumPy 2.2.6 run `python analysis/tools/benchmark.py audit --out review`. Open review/README.md for the results.

## Detailed workflows

[Task registry](TASKS.md) · [Scores, outages and physical references](../experiments/unified/scope/README.md)

[Paper and figure guide](../paper/README.md) · [Protocol sensitivity](../experiments/unified/stability/README.md) · [Later decisions](../experiments/unified/decision/README.md)

Use R1 (Kp), R2 (F10.7) and R3 (X1+ flare days), stored as T1, T3 and T2, with python analysis/tools/benchmark.py core --out numbered. T2 uses training rows matched to entrants. The core is a small example with six T1 services. Rebuild the paper's eleven-service study and the paired time analysis from the repository root in an x64 MSVC tools shell.

~~~sh
python analysis/tools/benchmark.py study --out scores
python experiments/unified/time/run_all.py time-out
~~~

[Time blocks, omissions and fixed actions](../experiments/unified/time/README.md) · [Figures and tables](../paper/README.md#locate-the-evidence)

**Start with the [three-task evaluator](../experiments/unified/README.md).** From the full repository root use Python 3.11 and NumPy 2.2.6. Run `python analysis/tools/benchmark.py all --out examples` to compare and replay two sample submissions on KP, D5 and D6. Run `python analysis/tools/benchmark.py matrix --out core` to check the separate 48-pair development comparison with the broader D5 fit. The checkout and current comparison kit use joint KP calibration. KP demo and compare accept --per-lead for separate caps.

## Additional studies and tools

[Ranking reliability, additional services, event definitions and external tasks](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/reliability/README.md). From the full repository root run `python experiments/reliability/replay.py trial-reliability` with Python 3.11 and NumPy 2.2.6. This uses archived predictions and external pair tables. The linked instructions describe separate refits and required data versions. Use the full repository for the protocol sweep and annual decision tests.

**Compare two models on KP, D5 or D6.** [Prepare, submit and replay](../experiments/certify/README.md) from the repository or [comparison kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip). Use `python experiments/certify/run.py demo D5 --out trial-days` with NumPy 2.2.6.

[Explore detection curves, false coverage and outage-aware training](../experiments/warnings/cost/README.md) on the same calendars.

Use the folder containing **spacewx/**. Start with D5 for a complete offline example, including verification. Each command that creates results expects an unused output path.

| I want to | Start here | Requirements |
|---|---|---|
| Get a score | [First demonstration](#get-a-score-offline) · [Choose a task](#choose-a-task) | Python 3.11 |
| Work interactively | [Nine notebooks](../experiments/support/examples/notebooks/README.md) | Jupyter kernel |
| Train and select a model | [Splits and exports](DATASETS.md) · [Reference scores](LEADERBOARD.md) | NumPy for D4, D5, D6 and KP |
| Bring predictions | [CSV or Python](#try-your-own-model) · [D1–D3 setup](#local-scalar-training) | Additional local files for D1–D3 |
| Run a saved network | [Predict without training](../experiments/neural/README.md) | NumPy |
| Test common outages | [Paired scorer](#compare-models-on-the-same-missing-reports) · [Neural study](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/stressnet/README.md) · [Candidate order](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/stressnet/orders/README.md) | NumPy |

For numerical checks use NumPy 2.2.6. The wheel installs the Python package. Use the extracted starter or a checkout for notebooks, experiment scripts and [checks](../experiments/support/examples/tests/README.md).

## Get a score offline

```sh
python -m spacewx list
python -m spacewx demo D5 --out trial
python -m spacewx demo D5 --model alternative --out second
python -m spacewx.selftest
```

Compare **trial/scores/scores.csv** and **second/scores/scores.csv** by period, clock, cycle and label source. Lower Brier loss is better. Both use 4,840 test decisions, including repeated forecasts for the same day. The first uses the latest value with a training-rate fallback. The second fits a smoothed event rate per value bin using dated training examples. These four commands need no packages, account, model download or accelerator. For a guided example open [D5.ipynb](../experiments/support/examples/notebooks/D5.ipynb) with a Python kernel in this folder.

**Reproduce the paired example in the technical guide.** [Compare models on the same missing reports](#compare-models-on-the-same-missing-reports) with NumPy. The additional [paired notebook](../experiments/support/examples/notebooks/Paired.ipynb) accepts a forecast for every possible surviving report.

## Replay the current paper

To test an external probability file, follow [one CSV from training to joint warning bounds](../experiments/choice/README.md#add-one-service-with-a-csv). For a sample bilingual report, run `python experiments/choice/entrant.py joint --demo --panel fixed-year25 --lost 175 535 --out view` and open view/index.html.

Use a full checkout or [extract the complete choice kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/studies/SpaceWx-Bench-Choice.zip). This study has its own calendar, forecast bank and participant interface. From that root with NumPy 2.2.6, try the following examples. For a no-install view, download the [interactive page](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/paper/Choice.html) and open it locally.

~~~sh
python experiments/development/ridge/witness.py
python experiments/choice/replay.py --panel fixed-year26 --case unchanged --out retained
python experiments/choice/compare.py --case third-run
~~~

The first command checks both shortest examples with the same false alerts and all ranks preserved. The second keeps the 2026 leader first but drops six timely detections. The third compares an updated fit to alerting at a numerical bulletin value of Kp 5. These are three distinct tests. To try your own model, supply probabilities for every candidate bulletin in [the CSV interface](../experiments/choice/README.md#add-one-service-with-a-csv). [Paper, tables and code](../paper/README.md)

## Choose a task

The table below describes the original demo and export commands. The separate [development workflow](DATASETS.md) splits those historical pools and supplies extra D6 history.

| Code | First available problem | Training and evaluation | Files you supply |
|---|---|---|---|
| D1 | Wind field magnitude, 72 h | 4 annual folds, 692 origins, 671 measured. Scalar inputs, nT | 219 pinned Wind files or use prepare |
| D2 | Dst, 24 h | 3 annual folds, 8,760 measured targets, nT | 16 exact annual OMNI2 files, 2010–25, or use prepare |
| D3 | Cross-mission radial speed, 24 h | 2 directions, train on source orbits. 419/522 Solar Orbiter and 349/818 Parker targets verified, km/s | 14 COHO files and two trajectory tables with receipts, or use prepare |
| D4 | Probability of Kp ≥ 5 in a three-hour bin | 46,784 training and 38,720 test rows | Ready offline |
| D5 | Probability of an X1+ peak that day | 5,848 training and 4,840 test rows | Ready offline |
| D6 | US 23 UTC observed F10.7 forecast at 21, 45, 69 h | Fixed rules on 3,012 uses. MAE in sfu | Ready offline |
| KP | D2 + D4, combine a classifier with a bulletin | 11,672 training and 9,664 test rows, 24 and 48 h, header clock | Ready offline |

Each row describes a supported experiment. For the other clocks, targets, longer historical series, solar images, storm classifiers and exact paper grids see the [research protocols](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/experiments/decisions/START.md). The KP example changes the prediction combiner. Fitting the underlying D2 classifier requires original inputs. No score pools tasks.

### If an upstream edition changes

Use the exact edition specified in the source manifests and follow [source-specific terms](../SOURCES.md). D1–D3 keep observations local. If a provider replaces Wind, OMNI2, COHO or ephemeris files, use a verified local copy or the [published comparisons](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/docs/REPRODUCE.md). A published summary cannot grade a new prediction. For an immediately trainable example use the KP training split or the D4/D5 alternative. For a continuous target try D6. These are different tasks and must retain their own labels. D4–D6 and KP include the eligible historical views and held-out verification needed for the listed examples.

## Guided notebooks

[D1](../experiments/support/examples/notebooks/D1.ipynb) · [D2](../experiments/support/examples/notebooks/D2.ipynb) · [D3](../experiments/support/examples/notebooks/D3.ipynb) · [D4](../experiments/support/examples/notebooks/D4.ipynb) · [D5](../experiments/support/examples/notebooks/D5.ipynb) · [D6](../experiments/support/examples/notebooks/D6.ipynb) · [KP](../experiments/support/examples/notebooks/KP.ipynb)

Open a notebook from experiments/support/examples/notebooks/ or the repository root. See the [notebook guide](../experiments/support/examples/notebooks/README.md). For D1–D3 follow the local **prepare** step below. The other four work with just a Python kernel. The CLI does not require Jupyter.

## Train a model on historical data

[Task cards and split rules](DATASETS.md) · [Notebook](../experiments/support/examples/notebooks/Develop.ipynb) · [Reference scores](LEADERBOARD.md) · [Contribute](../.github/CONTRIBUTING.md)

D4, D5, D6 and the linked KP task include training, validation and test inputs. D1–D3 offer artificial practice windows offline and use pinned local observations for scoring. Use CPython 3.11 with NumPy 2.2.6 for the reference examples.

~~~sh
python -m spacewx splits D5
python -m spacewx develop D5 --out first-fit
python -m spacewx export-splits D5 --format npz --out arrays-d5
~~~

For D5 expect **2,832 train / 2,544 validation / 4,840 test**. Inspect first-fit/selection.json and first-fit/scores/scores.csv. Test exports omit verification labels. Read [how to fit your own model](DATASETS.md#use-a-model) before comparing results.

To work outside this folder, install from the extracted root with **python -m pip install .** or download the [wheel](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/spacewx_bench-2026.12.17-py3-none-any.whl) and run **python -m pip install spacewx_bench-2026.12.17-py3-none-any.whl**. The wheel needs NumPy. PyArrow and PyTorch are optional for Parquet and DataLoader respectively. The [standard-library demo](#get-a-score-offline) runs directly from source.

## Run a pretrained neural model

[Neural models, costs and paired comparisons](../experiments/neural/README.md) · [Scores](../experiments/neural/results/scores.csv) · [Validation and training costs](../experiments/neural/results/cost.csv)

From the extracted root with Python 3.11 and NumPy, run the following. No PyTorch installation or new data is needed for the four packaged tasks. Try D4, D5, D6 or KP and choose a new output directory each time.

~~~sh
python experiments/neural/predict.py D5 --out first-neural
~~~

The example uses one validation-selected seed-specific checkpoint. The study reports all three seeds separately and their mean loss. For D1–D3 use local inputs and retrain. The original paper results keep their original training protocols.

## Try your own model

Choose **CSV** or **Python**. Both use the same schedules. Replace D5 below with D4, KP or D6. For D6 training examples use **export-splits** instead of the fixed-rule **export**.

```sh
python -m spacewx export D5 --out inputs
```

Use train.csv to fit, test.csv for features and D5.csv as the blank template. Keep every key and the original row order. Fill the last column with probabilities from 0 through 1 or flux in sfu for D6. Save the completed template as mine/D5.csv. The sealed demo directory is immutable. To edit a demonstration copy its prediction CSV only, leaving seal.json behind.

```sh
python -m spacewx score D5 --submission mine --out evaluation
```

Python example with a new rule for KP. The native probability is a frozen prediction. Zero Kp is valid. The empty string means no bulletin.

```python
from spacewx import load_dataset


def fit(train):
    def one(row):
        p = float(row["native"])
        if row["kp_thirds"] == "":
            return p
        flag = int(row["kp_thirds"]) >= 15
        return 0.75 * p + 0.25 * flag

    return one


data = load_dataset("KP")
predictions = data.predict(fit, "mine-kp")
data.evaluate(predictions, "evaluation-kp")
```

Use `for train, cases in data.folds()` to inspect a fold. For bulletin tasks training rows and test cases use mapping keys. Test cases omit verification labels. In KP, D4 and D5 train with dated 2023–24 examples only, with the February 2025 embargo. Ignore unavailable training labels. Keep clock, cycle and lead explicit. Each forecast may read only that decision's row. D4 and D5 use cycles 0–3 in chronological order, fields value_0 through value_3 and ready times. Compare the GFZ and DGD Kp labels separately, and the science and edited flare proxies separately. The two clocks are printed eligibility and a five-minute archival allowance. All timestamps use UTC. Test labels are public and historical. A digest cannot prove blind submission or genuine delivery.

### Check a local edition

From the full checkout, run `python experiments/development/check_inputs.py D1` to list the expected files. Add `--source PATH --json` to inspect a local source folder. Use D2 or D3 to check their editions. This does not download, alter, or truncate source files. See [how to read the report](DATASETS.md#verify-local-editions).

## Compare warnings without compiling

[Fixed public comparison](../experiments/fair/README.md) accepts your probabilities for Kp or daily flare peaks. [Conditional replay](../experiments/boundary/README.md) instead preserves selected model orders.

## Local scalar training

For multiple tasks, use `python experiments/development/input_plan.py --tasks D1 D2 D3 --prepare new-calendars` in the full checkout after installing the CPU environment. This runs the existing task builders in order and can access providers. Add --local-only with --d1, --d2 and --d3 paths to require matching local originals. A changed edition stops the affected build. Any earlier completed tasks remain. Choose a fresh folder for a retry.

Plan all three downloads locally with `python experiments/development/input_plan.py`. This lists the preparation commands and makes no network requests. Add any of `--d1 PATH --d2 PATH --d3 PATH` to verify existing folders and `--json` for missing editions, SHA-256 and receipts. A changed provider version can prevent exact reconstruction.

Install the locked CPU environment in a fresh Python 3.11 virtual environment. On Windows x86-64 use `reproduce/wheels/requirements-c2-win64.lock`. On Linux x86-64 use the following.

```sh
python -m pip install --require-hashes -r reproduce/wheels/requirements-c2-linux64.lock
python -m spacewx prepare D3 --out local/D3
python -m spacewx demo D3 --calendar local/D3 --out model
python -m spacewx export D3 --calendar local/D3 --out arrays
python -m spacewx orbit D3 --calendar local/D3 --submission model/predictions --out comparison
```

Run **prepare** once. It can retrieve the specified historical files and rejects different versions. For offline use append `--source PATH` pointing to a wind directory named wind, an OMNI2 directory or a spacecraft directory containing both annual files and receipts. Reuse a verified calendar with `--calendar`. A digest failure can mean the provider changed a file. Keep an exact local copy if allowed. Never relax a pin to obtain the same score. D2 requires original OMNI2 bytes. If unavailable use the packaged KP inputs or the [published storm summaries](https://github.com/zubin-zhou/SpaceWx-Bench/tree/main/experiments/ranking/checks). We cannot guarantee retrieval of past editions. Keep raw files, predictions derived from restricted observations, local folds and coverage tables private.

**For D1 or D2**, substitute the code in the first three task commands. The orbit command applies only to D3. The output contains an example model and scores, independently checked calendars and a folds directory. Export writes one NumPy NPZ per fold and blank CSV files. Use `numpy.load(path, allow_pickle=False)`. Train and test arrays have dimensions sample × 24 hours × channel in order t−25 through t−2. Masks mark finite readings. Derive preprocessing only from training rows. Preserve train_weight and group, particularly for spacecraft folds. The fold callback receives train.x, train.y, train.weight and train.channels. Its predictor receives one case.x, group and issue and target keys. Return a scalar in physical units or None to abstain. In a scalar CSV omit abstentions, retain issue_utc and target_utc, and keep both D3 direction files. Place completed files together in a new submission directory. Run **score** as above with the task and calendar.

The default scalar example fits a regularized linear model. `--model alternative` uses a six-reading mean where available. `--model torch` fits a small network if a supported local PyTorch is installed. These are integration examples. The score JSON includes calendar_summary with coverage, shared forecasts, policy RMSE and paired intervals. A negative RMSE difference favors the candidate.

D3 **orbit** separately compares against a 72 h forecast with a 400 km/s terminal fallback. The 24 h candidate replaces it on issued rows. Without a submission the published strict comparison runs. Orbit weights sum to one on the full calendar. Verified-only estimates reweight within observed orbits. The sensitivity interval assumes 125–1,000 km/s for unmeasured targets. The published reading-only diagnostic holds the fitted map constant on 349 and 193 paired cases and is independent of the submitted model. Never train on coverage or verification outputs.

## Compare models on the same missing reports

With CPython 3.11 and NumPy 2.2.6, run from the extracted folder. All the inputs for these commands are included. No accelerator or network is needed. [Walk through a submission](../experiments/support/examples/notebooks/Paired.ipynb).

~~~sh
python -m spacewx paper --out paper-test
python -m spacewx replay paper-test
python -m spacewx compare KP --first joint --second boost --year 2026 --segments free --out trees
python -m spacewx compare D6 --first trend --second midpoint --out radio
python -m spacewx.paired.test
~~~

Read **summary.csv** first. Positive favors the first model. A positive minimum means it wins for every allowed list on this archive. A negative minimum with a positive maximum means the order can reverse. **report.json** identifies both missing lists, the fallback, sample sizes, integer scale and forecast hash. Each **min.csv** or **max.csv** trace gives the selected option and both forecasts for every scheduled use. Divide the sum of gain_units by the denominator. **replay** checks the sealed forecasts and traces and solves both endpoints again. File hashes detect changes relative to the saved report. They do not prevent use of future information by a submitter.

**paper** tests [Figure 1 and Table 5 in the task protocols](../paper/Protocols.pdf), the 2025 header example, 24 and 48 h with equal weight. The joint model gains 2.182 over raw native, 1.424 over calibration on all training rows and 1.473 over calibration on the same covered training rows, in Brier points times 1,000. Against the last comparator the minima are +0.597, −0.232 and −1.131 at one, two and unrestricted runs of up to 33 losses in total. The first unrestricted nonpositive result is at ten. Against tuned the two-run minimum is +0.197. Against boost it is +0.168. Neither comparison stays positive with unrestricted runs. These are outcome-informed historical stresses. Actual delivery probabilities are unknown.

### Submit forecasts in a CSV

~~~sh
python -m spacewx options KP --year 2025 --clock header --out inputs
python -m spacewx compare KP --submission inputs/template.csv --second joint --out mine
python -m spacewx options D6 --out states
python -m spacewx compare D6 --submission states/template.csv --second trend --out my-radio
~~~

Edit only **prediction** in template.csv. Keys and row order must match. The template runs as supplied and implements the equal mixture or midpoint. Use only the corresponding **features.csv** row and, on KP, the historical **train.csv** for fitting. Keep the same year and clock in both commands. Do not inspect future states, other origins, verification files or use the number of later releases as a feature. A missing KP bulletin in training is a blank, a zero Kp is valid. Kp values are in thirds. Predict a probability for Kp ≥ 5 in [0,1]. D6 takes nonnegative sfu and has no training split here. Its paired states preserve or remove the previous reading. The evaluator supplies terminal outputs, including rows with no option. Never submit a single forecast per target when several states are possible.

| Choice | Meaning |
|---|---|
| KP models | joint logistic model, tuned least-squares mixture, half equal mixture, boost shallow trees, cal full calibration, matched covered-sample calibration, native raw probabilities |
| KP access | header, modified or wmo. Keep the latest eligible survivor. When none survives use cal. The native comparator stays raw throughout. Both mixtures here use cal at exhaustion. |
| D6 models | trend, midpoint, persistence or bulletin. Score the 981 complete release days at 21, 45 and 69 h with equal weights. Suppress a lost historic input on later uses. Both models use 100 sfu if the current release is lost. |
| Limits | --cap sets the total number of distinct lost versions (0–100). Default is floor of 5%. --segments accepts 1, 2 (default), 3, 4 or free. Count runs in eligible order. |
| Further checks | [Full comparison study](https://github.com/zubin-zhou/SpaceWx-Bench/tree/main/experiments/warnings/pairs) includes alternative clocks, strong episodes, conditional bands and fixed historical scoring cases. |

### Which command matches the paired study?

The following teaching example **stress KP** uses the raw classifier as its reference and terminal prediction. Its default equal mixture gives −1.271 at full supply in 2025 and the alternative fitted mixture gives +1.030. Use **paper** for the original joint and matched comparison or **compare** to change one component.

## When can the same missing reports change three rankings?

[Shared outage study](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/stressnet/README.md) · [All paired ranges](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/stressnet/results/ranges.csv) · [Joint counts](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/stressnet/results/joint.csv)

From the starter root with Python 3.11 and NumPy 2.2.6 replay a list of 21 missing NOAA reports. Inspect **joint-demo/summary.csv** for the three seed-specific contrasts and their mean. The ranking switches under the mean losses on all three tasks. This example takes two runs in eligible file order but three if gaps break a run. The result depends on candidate selection and fallback.

~~~sh
python experiments/stressnet/replay.py --period 2026 --out joint-demo
~~~

## Teaching example with a fixed reference

Install NumPy from the CPU lock above or use NumPy 2.2.6. A pure model must give the same answer for the same input. A function that updates its state across calls or reads unrelated rows violates this experiment.

```sh
python -m spacewx stress KP --model alternative --year 2025 --cap 33 --segments 2 --out kp-risk
python -m spacewx stress D6 --cap 98 --segments 2 --out radio-risk
python -m spacewx.selftest --stress
```

To test your own predictor, call `from spacewx.robust import stress`, then `stress(data, "my-risk", fit=fit, cap=33, segments=2)`. It seals alternatives before joining verification. See issued.json, report.json and trace.csv. The minimum uses a common list of at most cap releases in at most segments runs, ordered by eligible release slot. Reported gain is reference loss minus candidate loss. KP uses native as a fixed reference, re-evaluates your function for each ordered surviving bulletin, and requires the native prediction when none survives. The calibrated matched reference in the paper is a different comparison. KP rounds Brier differences to 1e−11 before equal lead weighting and multiplies the reduction by 1,000.

D6 stress covers 981 complete active release days, not all 1,004 days. Losing today's release produces zero paired gain. Losing the required older release removes its trend input before rerunning the predictor. Compare with current-value persistence. MAE differences are rounded to 1e−7 sfu. The default two-run minimum at cap 98 is about 0.650 sfu. To inspect an individual loss on the full calendar use `demo D6 --lose HASH` with a report ID from test.csv. In this illustration both services fall back to 100 sfu if the selected current release is lost. A missing earlier value clears the prior field. The 100 sfu reserve is an example, not an operational estimate.

## Datasets

The [task cards](DATASETS.md#task-cards) use D1, D2 and D3 for source identifiers C1, C2 and C5. SEP and CME have separate event protocols. See [source records](../SOURCES.md) before redistributing inputs.

## Reuse and credit

See [data sources and rights](../SOURCES.md), [bulletin providers](UPDATE-SOURCES.md), [radio sources](../experiments/records/solar/SOURCES.md), [credits](../experiments/episodes/CREDIT.md) and [licence](../LICENSE). Retain attribution and source-specific restrictions. Original code is MIT. No receipt logs or restricted observations are provided. Internal replay does not demonstrate external adoption.

**Troubleshooting.** Run `python -m spacewx list` at the extracted root. For an existing output choose another directory. A provider error affects only that local task. Official paper comparisons, annual D2 validation and sensitivity intervals have their own [reproduction guide](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/docs/REPRODUCE.md).
