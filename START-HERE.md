# SpaceWx-Bench | Compare two forecasts

[Link one D7 predictor to R1](REPLAY.md) · [Score ordinary CSVs](EVALUATION.md) · [Check the observation-history study](analysis/history/README.md) · [Verify D1–D3 inputs](docs/ACCESS.md)

The linked example applies one fitted predictor to every eligible bulletin and compares it with Fusion. The **start.py** examples below use separate task adapters. Their default R1 reference is Linear.

## Try the primary evaluation

Run these commands from this directory with Python 3.11 and NumPy 2.2.6. Use a new output directory for each run.

~~~sh
python analysis/audit.py
python analysis/audit.py intervals
python analysis/audit.py matched
python analysis/primary/bench.py example --tasks D7 --out demo
python analysis/primary/bench.py score D7 --csv demo/D7/calls.csv --out checked
~~~

Compare demo/primary.csv with checked/primary.csv. Expect 9,664 scheduled predictions and 4,840 verified 24-hour forecasts. [Score your own CSV or replay alternative inputs](analysis/README.md). [Check the input comparisons, storm overlap and outage counts](analysis/matched/README.md). The first command requires only standard Python. Rebuilding all original archived policy tables requires the [full checkout](https://github.com/zubin-zhou/SpaceWx-Bench).

## Check the paper before running a model

Open **Evidence.html** locally and choose an issue year. The report compares forecast coverage with the share of severe storm times retained. The archive panel keeps the warning rule fixed. All values are embedded. To recalculate the differences from the included aggregates with standard Python 3.9 or later, run

~~~sh
python evidence.py
python evidence.py --json
~~~

Expect a pooled Dst gap reduction of 0.603 nT and nine timely detections in each archive on shared 2024 slots. Check 2023 separately. For a source-level Dst refit, use the [full comparison guide](https://github.com/zubin-zhou/SpaceWx-Bench/tree/main/experiments/comparisons/external). The full refit needs provider data. These arithmetic checks use aggregate tables. Upstream observations for D1–D3 are obtained separately.

## Compare warning policies

Open **Explore.html** locally. Switch between hits and a score that includes false alarms. The services use the same files in each stress scenario. The archive column separately removes NCEI issues missing in IEM. All results are embedded.

With Python 3.9+ and no extra packages, run these from the extracted starter.

    python quick.py --verify
    python quick.py --year 2025 --a tree --b invert --cost 0
    python quick.py --year 2025 --a tree --b invert --cost 48
    python benchmark.py tables --out tables

The first command verifies the ZIP members after extraction. In a full checkout omit --verify and use experiments/support/SHA256SUMS for repository integrity. The next two commands compare the same pair by timely hits and at 48 false hours per hit. The last rebuilds the baseline matrix from released scores. To evaluate your own predictions use the adapter below.

## Run a model locally

Use a full checkout or extract the Start ZIP. Work beside start.py. Use Python 3.11 with NumPy 2.2.6. The examples run locally with no network after setup.

[Try the notebook](walkthrough.ipynb) · [Read the model](guide_model.py) · [Change tasks](#bring-an-adapter) · [Check versions and attribution](docs/RELEASE.md)

## First result

~~~sh
python start.py --inspect
python start.py --out first
~~~

The default runs D7 (geomagnetic prediction) and R1 (event warnings under shared file losses). Open first/scores.csv. The first rows are Brier losses by year and lead. The R1 rows are your hit count minus the reference service's. Each retains the original scoring report and the lists of files attaining the two endpoints. The bundled model demonstrates the interface.

## Try a second adapter

[guide_model.py](guide_model.py) adds a training-frequency candidate for D7 and exposes the R1 rule in a short Python file. Run this command from the same directory. Jupyter is optional.

~~~sh
python start.py --tasks D7 R1 --model guide_model.py --note "D7 training only. R1 fixed blend." --out trial
~~~

| R1 hit difference vs Linear | Intact | Lowest | Highest |
|---|---:|---:|---:|
| 2025 | 0 | −2 | +5 |
| 2026 | −5 | −6 | −1 |

In 2025 the intact services tie. At the lower endpoint the entrant detects 20 events and Linear detects 22. Inspect trial/R1/report/witnesses.json under periods, 2025, low. Both lose the files listed under missing. The models section gives hits, false hours and changes by event. In 2026 the raw report lists Linear first, so its high endpoint supplies the entrant's low. The [notebook](walkthrough.ipynb) resolves both orientations and checks the arithmetic.

## Read a score

| Row | Score | Low and high |
|---|---|---|
| D1–D3 | RMSE on the retained calendar, D3 weighted by orbit | See the per-task JSON for verification coverage |
| D4, D5, D7 | Brier loss on labeled decisions | Lower scores are better |
| D6 | Mean absolute error in solar flux units | Lower scores are better |
| R1, R2 | Extra timely events or flare days versus the reference | Worst and best margins over the same allowed file losses |
| R3 | Reference MAE minus your MAE | Positive margins favor your entry |

Low above zero means your service leads throughout the pressure test. A range with both signs means the order can change. These ranges describe possible differences on fixed dates. They give no probability for the scenarios. The original report may present the opposite subtraction order. The launcher always puts your entry first. D and R answer different questions and should not be averaged.

## Bring an adapter

Edit a copy of example.py. Define candidates(task) for D tasks and fit(task, train, validation) for R tasks. Fit preprocessing on training data. Use only eligible fields and validation scores to choose settings. Each R prediction must depend only on the supplied option. Never use archive rank. Keep a dated statement of training and pretraining sources with --note. Importing a model runs its Python code. Use trusted adapters only.

~~~sh
python start.py --tasks D4 D5 D6 D7 R1 R2 R3 --model example.py --note "Bundled example, no external training" --out seven
~~~

Use a fresh output folder for each run. The seven tasks above need no network, compiler or GPU after setup. Inspect run.json for model and calendar fingerprints. The launcher records a declaration without verifying training provenance. Private inputs, row predictions, paths and logs stay local. A failed task is marked blocked, other selected tasks can finish and the process exits with status 2. Inspect the per-task log and input report.

## Access D1, D2 and D3

To run from a separate repository, set CHECKOUT to the trusted checkout path. The starter also supports the direct [edition audit and calendar build](docs/ACCESS.md). Use the scalar environment listed there. Check source and usage terms in docs/ACCESS.md. The offline starter excludes upstream data. Use an input parent with D1/wind, D2 and D3 beneath it. The first command only inspects versions. The second checks inputs, builds the calendars and scores each model. The third reuses complete prepared calendars under an existing parent with D1, D2 and D3 subdirectories.

~~~sh
python start.py --repo CHECKOUT --tasks D1 D2 D3 --sources RAW --inspect
python start.py --repo CHECKOUT --tasks D1 D2 D3 --sources RAW --out built
python start.py --repo CHECKOUT --tasks D1 D2 D3 --calendars PREPARED --out reused
~~~

For a calendar produced by the second command, its parent for --calendars is built/prepared-D1 for D1, and similarly for D2 and D3. Supply --sources with --calendars to check raw editions again. If only prepared calendars are given, use ones you trust. A recorded hash describes the artifact and does not prove its origin. The optional --fetch switch explicitly permits upstream access. It can fail when editions have changed. Never replace a missing edition silently. The verified local route needs no live provider access. Use benchmark.py for individual tasks, alternative references or full solver studies.
