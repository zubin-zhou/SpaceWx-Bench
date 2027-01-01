# Forecast scoring from a checkout

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

Use Python 3.11 and NumPy 2.2.6 from the repository root. Use `python -m spacewx evaluate --help` to list inputs. Only run trusted adapters. Python executes the file locally.

## Start from a model

Copy this baseline into `my_model.py`. Replace the constant with your own model. The runner calls each fit function once per fold and passes unlabeled validation and test partitions to the predictor.

```python
import numpy as np

def fit(train):
    mean = np.average(train.y, weights=train.weight)
    def predict(batch):
        return np.full(len(batch), mean)
    return predict

def candidates(task):
    return {"mean": fit}
```

```sh
python -m spacewx evaluate D7 --model my_model.py --out trial
```

For notebooks, run the equivalent in a fresh directory.

```python
import spacewx
from my_model import candidates
scores = spacewx.run_forecast("D7", "trial_api", models=candidates("D7"))
```

Return a one-dimensional array in original row order. Use finite probabilities for D4, D5 and D7, nonnegative flux for D6 and physical values for D1–D3. Fit preprocessing only on training rows. See [fields and masks](UNIFIED.md). For image-aware D5/D6 adapters add `--suvi` and optionally `--assets PATH` for local image assets. For D1–D3 pass `--calendar PATH` to the [prepared task calendar](DATASETS.md).

Omit `--model` to run the ridge baseline. Supply several named factories to select by validation loss independently per fold. Inspect `selection.json`, `predictions/` and `scores/`. KP is a legacy alias for D7. Adapters receive D7, while legacy prediction files retain KP.csv.

## Start from predictions

```sh
python -m spacewx export D7 --out template
python -m spacewx evaluate D7 --submission template --out scored
```

Between commands, fill the prediction column of KP.csv without changing keys or order. Supply the directory. For an unchanged previous run use its predictions directory directly. Keep sealed runs intact. This path only writes scores.

For [warning evaluation](REPLAY.md) retain validation predictions and score each eligible bulletin replacement. A single test forecast per call cannot determine outage behavior. Run `python examples/check_forecast.py` to compare D4–D7 against the original scorer.
