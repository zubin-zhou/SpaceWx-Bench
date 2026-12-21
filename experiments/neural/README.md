# Neural and classical forecasts on the same calendar

[Design fixed before training](DESIGN.md) · [Task cards](../../docs/DATASETS.md) · [All scores](results/scores.csv) · [All costs](results/cost.csv) · [Selected models](results/choices.csv) · [Sensitivity](results/sensitivity.csv)

**A practical starting point.** Keep ridge for Dst until a costlier alternative shows a clearer benefit. For flare days, try a small MLP alongside the bulletin and ridge baselines. For F10.7 check each lead against both persistence and ridge. The selected neural models did not consistently beat the simpler approaches.

## Try a trained forecast without fitting

With Python 3.11 and NumPy, run from the repository or extracted starter root. The model was chosen by validation for seed 17. This one run does not average the three seeds.

~~~sh
python experiments/neural/predict.py D5 --out first-neural
~~~

Substitute D4, D6 or KP. Add **--model mlp** or **--model resnet** and **--seed 43** or **--seed 101** for another checkpoint. The command saves predictions and official scores and checks every panel against the matching seed. The [24 numeric states](weights.zip) contain fitted parameters and normalization statistics. They exclude observations and individual forecasts. Sources include the [bulletins, verification and GFZ Kp records](../../docs/UPDATE-SOURCES.md), [radio archive](../records/solar/SOURCES.md) and [underlying sources](../../SOURCES.md). Retain the credits and archive terms. The networks were trained on the historical views for this release. For D1–D3 prepare your own local inputs and fit locally.

~~~python
from spacewx import load_split
from experiments.neural.predict import pretrained

s = load_split("D5")
probabilities = pretrained("D5", seed=17)(s.test)
print(probabilities.shape)
~~~

## Try D5 on a CPU

Run these commands from the extracted starter or repository root with 64-bit Python 3.11. Use a clean environment and new directories. Install a CPU build of PyTorch for your platform if needed. Training only needs the packaged data for D4, D5, D6 or KP. The commands below keep the numerical network weights and predictions locally.

~~~sh
python experiments/neural/check.py
python -m pip install numpy==1.26.4 scipy==1.15.3 scikit-learn==1.7.2 torch==2.4.1
python experiments/neural/train.py D5 --out fitted
python experiments/neural/restore.py D5 --run fitted --out restored
python experiments/neural/compare.py D5 --run fitted --out comparison
python experiments/neural/verify.py D5 --run comparison --out checked
python experiments/neural/sensitivity.py D5 --run fitted --out additional
~~~

The first command needs only the standard library. It checks the released tables, validation winners, costs and score receipts. It cannot independently reconstruct predictions. The following commands fit the candidates, reload the selected states, evaluate paired predictions, compare with the original scorer and run additional checks. Read **comparison/D5/choices.csv**, **comparison/D5/cost.csv** and **comparison/D5/scores.csv**. Repeated runs in different environments can vary in their last digits or select different checkpoints. Restore in the same runtime and thread configuration used for fitting.

To cover the full set, replace D5 with **D1 D2 D3 D4 D5 D6 KP** in all five experiment commands after [preparing local calendars](../../docs/START.md#local-scalar-training). The default paths are local/D1 through local/D3. Point --local at their parent if needed. Use the locked environment for preparing and officially scoring the scalar tasks. The scripts import the included source tree directly. Keep restricted observations, split arrays, fitted states and predictions local. No downloads are required by these scripts.

## A model you can reuse

[models.py](models.py) exposes a candidate generator. Each model accepts the unlabelled partition and emits one forecast per row. The generator continues training the same instance. Save a copy before advancing. This example uses the existing selection API to compare fixed checkpoints independently of the timing study.

~~~python
import copy, torch
from spacewx import load_dataset
from spacewx.selection import develop
from experiments.neural.models import candidates

torch.set_num_threads(1)
def at(epoch):
    def fit(train):
        for step, model in candidates("D5", "mlp", train, 17):
            if step == str(epoch):
                return copy.deepcopy(model)
    return fit

develop(load_dataset("D5"), "my-mlp", {str(e): at(e) for e in (2, 6, 12)})
~~~

Use the same factory interface to add a new architecture. Supply a function that takes only a training partition and returns a row-wise predictor. Keep the test schedule fixed. Test features may contain missing values and the scoring archive has historical truth. Do not fit transforms on future rows. For timing, use the single training trajectory in train.py. The short example refits from scratch for each checkpoint.

## What was compared

Use [the 13 development partitions](../development/manifest.csv). Retain all decisions, train-only statistics, normalized sample weights, and validation-only selection within each fold. The 75 panels retain the same calendar, verification source, lead, clock, update and transfer direction for all competitors. A panel is one scoring condition. Many panels share events. Unknown labels remain unknown.

* **Classic** selects between a train mean, a task rule, ridge, an additional residual ridge for continuous targets and histogram gradient boosting. The rules use the most recent eligible value for D1–D3, the latest bulletin for D4/D5, current or reserve for D6 and the native classifier probability for KP. If the specified D1–D5 value is unavailable, use the training average. The two fixed rules each have one validation score. Each learned family has three.
* **Neural** independently selects an MLP (64 and 32 hidden units), a residual MLP (two 32-unit blocks) or, for D1–D3, a mixer over six four-hour patches with 24 hidden channels. It averages the three separately scored losses, never the forecasts. All three seeds remain visible. No winner is chosen by test score. The examples use 2,561–17,537 parameters. The patch model sees exactly the same 24 hours as other families.
* Ridge fits directly or relative to the task rule. Boosting and neural methods estimate a correction to the rule on continuous tasks. Binary models output probabilities. Missingness indicators accompany train-standardized inputs. The neural objective uses weighted squared error or D6 absolute error, with AdamW, gradient clipping and validation at epochs 2, 6 and 12. The boosted tree uses squared-error fitting with 15 leaves at most and checks 12, 36 and 72 iterations. D6 selects on MAE for all candidates.
* Equal validation counts by family do not equalize cost or menu size. [Post-hoc comparison](results/matched.csv) fixes **six looks per side per seed** using direct ridge and boosting against MLP and residual MLP. This removes the patch mixer, the fixed rules and residual ridge. The method pool also changes. The [extra comparisons](results/sensitivity.csv) include direct ridge and boosting individually, D2 by issue year and three block lengths. These checks were added after reviewing initial results. No new forecasts were fitted.

## Outcomes

For each row, subtract classic loss from neural loss. Negative favors neural. Intervals are paired pointwise 95% percentiles from 2,000 draws. Resample intact 28-day target-date blocks within years, anchored on January 1, or verified destination orbits with equal orbit weight. Preserve all predictions of each sampled group and recompute each seed metric before averaging. Intervals condition on the three trained seeds and selected models. They omit multiplicity and training uncertainty. See the seed SD and 14/56-day variants in the CSV. These are previously examined retrospective periods. No future blind test, operational latency measurement or independent submission is claimed.

| Task | Classic | Neural | Difference interval | Interpretation |
|---|---:|---:|---:|---|
| D1 RMSE nT | 4.332 | 4.510 | −0.028 to 0.413 | No clear benefit |
| D2 RMSE nT | 22.431 | 22.300 | −0.313 to 0.055 | All three seed losses slightly lower, pooled interval crosses zero |
| D3 PSP to Solar Orbiter RMSE km/s | 110.83 | 105.42 | −7.56 to −2.90 | Only six verified orbits |
| D3 Solar Orbiter to PSP RMSE km/s | 94.72 | 97.00 | −3.07 to 7.89 | Opposite direction, eleven verified orbits |
| D6 21 h MAE sfu | 7.696 | 8.163 | 0.273 to 0.653 | Worse |
| D6 45 h MAE sfu | 11.867 | 11.558 | −0.479 to −0.144 | Direct ridge still lower at 11.202 |
| D6 69 h MAE sfu | 15.957 | 15.456 | −0.720 to −0.273 | Direct ridge still lower at 14.796 |

D2 in 2023, 2024 and 2025 changes by +0.088, −0.134 and −0.367 nT respectively. With six looks per side the pooled neural result is 22.391 nT. Removing each measured orbit in turn preserves the D3 difference sign in each direction. [Orbit checks](results/orbit.csv) cannot resolve the missing truth or limited source orbits.

| Probability task | Conditions with lower neural Brier | Interval wholly below zero | Wholly above zero | Lower with six looks per side |
|---|---:|---:|---:|---:|
| D4 | 4 / 32 | 0 | 8 | 4 / 32 |
| D5 | 32 / 32 | 13 | 0 | 20 / 32 |
| KP | 4 / 4 | 0 | 0 | 4 / 4 |

D5 selects the latest bulletin rule on validation for the classic policy. Against direct ridge the neural advantage occurs in 20 of 32 panels. The number of D5 intervals below zero changes from 15 to 13 to 11 for 14, 28 and 56 days. Do not use the repeated panels as independent wins.

## Computation

Linux, Xeon Gold 6530, one computational thread per fit, shared host with up to four task processes. Training used Python 3.10.19, NumPy 1.26.4, PyTorch 2.4.1 CPU execution and scikit-learn 1.7.2. The full official scoring used Python 3.11 in the existing calendar environment. Individual timing observations vary with host load. Training and inference run on CPU throughout. No accelerator, electricity or cloud price estimate is inferred.

| Task | Classic search s | Neural search s per seed | Neural search s all seeds | Classic / neural prediction µs per row |
|---|---:|---:|---:|---:|
| D1 | 1.604 | 3.541 | 10.622 | 0.884 / 5.008 |
| D2 | 70.326 | 93.037 | 279.112 | 0.895 / 6.195 |
| D3 | 0.124 | 0.892 | 2.676 | 1.537 / 3.219 |
| D4 | 0.415 | 2.066 | 6.199 | 0.782 / 0.391 |
| D5 | 0.099 | 0.337 | 1.011 | 0.009 / 0.521 |
| D6 | 0.130 | 0.589 | 1.766 | 1.645 / 0.773 |
| KP | 0.122 | 0.561 | 1.683 | 0.048 / 0.559 |

Search seconds sum wall durations across folds and eligible models. Neural per-seed time is the three-seed mean. Total search was 72.82 s classic and 303.07 s neural across seeds. The summed process CPU time was 372.64 s. These sums are not elapsed job duration. Include transforms, training, validation and copying winners. Exclude imports, warm-up, loading, checkpoint serialization, test scoring and bootstrap. Prediction times divide summed warm medians of five full-matrix calls by the number of decisions, including repeated seeds in both terms. They reflect batch throughput. They do not measure single-request latency. State bytes reflect uncompressed numeric NPZ or a serialized tree estimate, not peak RAM. Optimizer checkpoints are not included.

[Cost and validation records](results/cost.csv) · [Official score checks](results/verified.csv) · [Network replay](results/replay.csv) · [Contribution guide](../../.github/CONTRIBUTING.md)

Training produced 167 model/seed/fold records including fixed controls. All 105 selected neural states reproduced the saved test vectors exactly in the fitting environment. Both chosen policies were rechecked for every seed with the original scorers (300 comparisons) and both existing controls were checked in every panel (150 comparisons). For other individual families the shared metric implementation is used. Detailed per-row results remain local. The paper experiments use their original model settings.
