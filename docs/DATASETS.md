# Train, validate and test

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

[Indexed loader and SUVI example for a current checkout](UNIFIED.md)

**Replay IDs.** R1 pairs D7 storm alerts, R2 replays D6 radio flux and R3 replays D5 flare days. The stable protocol codes are T1, T3 and T2, respectively. Use the [migration table](TASKS.md#commands-and-compatibility) for older results.

[Task registry](../docs/TASKS.md) · [Scores, outages and physical references](../experiments/unified/scope/README.md)

For shared file outages on R1, R2 or R3, use [one CSV interface](../experiments/certify/README.md#bring-a-model). It exports train, validation, test, query options and a calendar manifest. Counts below refer to the broader forecasting tasks. In the outage view each eligible issue may require several predictions for different surviving inputs.

[Public Kp and D5 comparison](../experiments/fair/README.md) keeps the same outages for every entry. Conditional Kp audits can change the eligible set when the protected roster changes.

[Neural models, costs and paired comparisons](../experiments/neural/README.md) · [Scores](../experiments/neural/results/scores.csv) · [Validation and training costs](../experiments/neural/results/cost.csv)

[Setup](START.md) · [Runnable example](../experiments/support/examples/notebooks/Develop.ipynb) · [All 13 folds](../experiments/development/manifest.csv) · [Reference scores](LEADERBOARD.md) · [Contribute](../.github/CONTRIBUTING.md)

Use CPython 3.11 and NumPy 2.2.6 for the reference run. In a fresh folder try the **real D5 example**. It fits three models, chooses one by validation Brier loss and scores one fixed test schedule. Each output directory must be new.

~~~sh
python -m spacewx splits D5
python -m spacewx develop D5 --out trial
python -m spacewx export-splits D5 --format csv --out tables
~~~

Read trial/selection.json for all candidate losses and the selected model, trial/predictions for sealed forecasts and trial/scores/scores.csv for 32 separate evaluations. Open tables/fixed/manifest.json for names, counts, exclusions, times and checksums. The training file contains 2,832 decisions for 354 days. Test features cover 4,840 decisions for 605 days. A day has four cycles under two availability assumptions. Do not count these as independent flare events.

## Task cards

All times are UTC. Counts are **forecast decisions**, including unverified test cases. The [manifest](../experiments/development/manifest.csv) lists unique targets separately. Start is the earliest decision, end the last forecast target. Select a row by task and fold. All folds retain their existing test calendar.

| Task | Prediction and features | Train / validation / test | Evaluation |
|---|---|---|---|
| D1 | Wind field magnitude at +72 h. Field, speed, density, GSM Bz | Four test years 2023–26. First fold 1,280 / 148 / 183 | RMSE in nT over 671 verified of 692 |
| D2 | Dst at +24 h. Dst, speed, density, GSM Bz, field | Three test years 2023–25. First fold 66,428 / 7,178 / 2,920 | RMSE in nT over 8,760 verified |
| D3 | Cross-mission radial speed at +24 h. Speed history only | PSP to Solar Orbiter 77 / 42 / 522. Reverse 42 / 42 / 818 | Orbit-weighted RMSE in km/s. Respectively 419 and 349 verified |
| D4 | Probability of Kp ≥ 5 in a 3 h interval. Up to four bulletin values, cycle and clock | 23,360 / 21,248 / 38,720 | Brier by period, clock, cycle and GFZ or DGD label |
| D5 | Probability of an X1+ flare peak that day. Same layout as D4 | 2,832 / 2,544 / 4,840 | Brier by period, clock, cycle and edited or science label |
| D6 | Observed F10.7 at +21, +45, +69 h from 23 UTC. Current, forecast, prior, reserve when inactive, lead | 6,576 / 2,082 / 3,012 | MAE in sfu by lead. Compare with persistence |
| KP | Linked D2 and D4 task. Probability of Kp ≥ 5. Fixed native probability, bulletin Kp in thirds and lead | 5,816 / 5,312 / 9,664 | Brier by period and 24 or 48 h, header clock, GFZ |

**Available offline** after setup are D4, D5, D6 and KP. KP reuses upstream forecasts. It is a downstream blending task. D4 and D5 have a nominal header clock and a five-minute archival allowance. Only values available at that decision can be used. Repeated updates for the same target stay together.

**D1–D3** require [pinned inputs and local preparation](START.md#local-scalar-training) for real scores. Wind needs 219 files, OMNI2 needs 16 original annual files and D3 needs 14 COHO files plus both trajectories and receipts. Exact versions may disappear. Respect [source terms](../SOURCES.md). Keep local arrays and individual predictions private. You can test shapes and batching first with artificial data in arbitrary units. This fixture has no forecast score.

~~~python
from spacewx import sample
practice = sample("D2")
assert practice.train.x.shape == (64, 120) and practice.test.y is None
~~~

## Which Kp calendar should I use?

| Purpose | Entry point | Test decisions |
|---|---|---|
| Develop a combiner with the other tasks | [KP split](../experiments/development/manifest.csv) | 4,840 at 24 h and 4,824 at 48 h |
| Compete on the matched paper grid | [CSV interface](../experiments/choice/README.md#add-one-service-with-a-csv) | 4,824 at each lead, exactly the same bins |
| Check the updated fit | [Fixed vs rolling](../experiments/choice/README.md#select-a-model-before-evaluation) | 1,920 per lead from 3 February to 30 September 2026 |

KP uses archived native probabilities. On 2 February 2025 and 2 January 2026 only the shorter lead belongs to the development test. On the common test and validation bins the selected inputs agree. Training differs by eight extra 24 h targets and 15 retained bulletin choices after applying the new archive lock. Eight of those 15 have no replacement. See the [row counts and version crosswalk](../experiments/development/crosswalk.csv) and [matched ridge check](../experiments/development/matched.csv). Do not compare a pooled model that learns how to handle missing bulletins directly with a service using the shared Base fallback.

In the paper study, training uses only the latest eligible version on covered calls. The [entrant workflow](../experiments/choice/README.md#add-one-service-with-a-csv) takes all 29,868 validation and test options for the fixed schedule, including backups. Use a separate fit and 20,441 predictions for the rolling schedule. The same CSV can drive ranking, exact warning bounds and paired comparisons. The evaluator applies the same missing files to both leads and every service. Its query CSV omits labels. As with the development test views, outcomes can be reconstructed from public sources. This is an open historical benchmark.

## Verify local editions

D1–D3 require local data for formal scores. From the repository root run the read-only inventory. The command does not contact providers. Omit the source to list requirements, or replace PATH with the directory used by the task's preparation command.

~~~sh
python experiments/development/check_inputs.py D1
python experiments/development/check_inputs.py D2 --source PATH --json
python experiments/development/check_inputs.py D3 --source PATH --json
~~~

D1 checks 219 Wind files, D2 checks 16 OMNI2 files, and D3 checks 14 COHO inputs plus two trajectory files and their provenance. Inspect missing files, changed digests and mismatched receipts separately. A Wind prefix match alone requires a separate copy of the original length verified against its digest. Keep newer editions separate. Passing the identity check is only a preparation step. See [local training](START.md#local-scalar-training) and [access terms](../SOURCES.md).

## Use a model

~~~python
from spacewx import load_dataset, load_split
ds = load_dataset("D5")
s = ds.split()
print(s.train.columns, s.train.x.shape, s.val.y.mean(), s.test.y)
# Optional, after installing PyTorch
batch = next(iter(ds.train.loader(64, shuffle=True, seed=42)))
x, valid, y = batch["x"].float(), batch["mask"], batch["y"].float()
~~~

Arrays are rows by features. NaN means unavailable. The mask is true for observed features. The loader fills missing entries with zero and returns the mask and row index. Labels and normalized weights appear only for train and validation. Preserve the order of test predictions. Use issue, target and group together for identity. The NPZ files hold x, mask and columns. CSV and Parquet pair each feature with a validity flag. Install PyArrow for Parquet.

~~~sh
python -m spacewx export-splits D6 --format npz --out arrays
python -m spacewx export-splits D4 --format parquet --out columnar
~~~

To score your own model, return a function from training. It must emit one finite value per decision, probabilities in [0,1] or nonnegative flux where applicable. This small example fits a constant. Add further candidate factories in the dictionary before running. Each prediction must depend only on that row and the fitted model. Never learn from the distribution of future features.

~~~python
import numpy as np
from spacewx import load_dataset
from spacewx.selection import develop

def fit(train):
    mean = train.weight @ train.y
    return lambda part: np.full(len(part), mean)

develop(load_dataset("D5"), "my-run", {"train_mean": fit})
~~~

For real multi-fold work after preparation use the following. D1–D3 windows are flattened oldest hour first from t−25 h through t−2 h. Reshape x to (rows, 24, channels). D3 fold names are psp-to-solo-grid and solo-to-psp-grid.

~~~python
from spacewx import load_split, load_dataset
s = load_split("D2", "local/D2", fold="2024")
for fold in load_dataset("D3", "local/D3").splits():
    print(fold.fold, fold.train.x.shape, fold.test.x.shape)
~~~

~~~sh
python -m spacewx export-splits D2 --calendar local/D2 --fold 2024 --out dst
python -m spacewx develop D3 --calendar local/D3 --out transfer
~~~

## How time is separated

* D1 and D2 hold out the prior issue year from each original training pool, subject to its gaps and outer freeze. Inner training targets plus two hours must precede both December 5 of the year before validation and the first validation window. A past test year may become history in a later annual forecast. Never randomly pool folds.
* D3 reserves the last 20% of available source orbits rounded up. Earlier training targets plus two hours precede the first validation window. The destination spacecraft is for testing. The reverse direction has just one source orbit in each development partition. Do not infer population precision from row counts.
* D4, D5 and KP use 2023 targets with labels available before 2024-02-01. Validation decisions start no earlier than that freeze, with targets from February 4 through December 2024. Validation labels must predate the first February 2025 test decision. KP checks every historical event against the matching GFZ record in D4. D5 excludes 192 unknown, 8 late and 272 gap rows. Never turn unknown labels into negatives.
* D6 uses 2015–2020 targets with a 2021-02-01 label freeze, validation targets from 2021-02-04 through 2022-12-29 and test targets from 2024-01-01. The extra development data use dated verification copies and historical US releases with simulated eligibility. See [radio sources](../experiments/records/solar/SOURCES.md). The full repository can reconstruct them with **python experiments/development/history.py rebuilt.zip**.

The example fits scaling, imputation and coefficients on train. It selects separately per fold by weighted squared error, Brier or MAE. Ties follow candidate order. It does not refit. It writes all forecasts before scoring. The prediction function receives no labels. Historical verification is accessible to the local scorer, so this is a reproducible retrospective exercise. There is no blind server or evidence of actual message arrival. The development interface is separate from the paper's **folds**, **demo**, **export** and common-report experiments. Their original fitting pools and fixed D6 rules are unchanged.
