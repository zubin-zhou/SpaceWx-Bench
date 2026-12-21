# Annual forecast submissions

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

The [policy task](README.md) chooses between fixed sets of forecasts using past losses. This interface lets a researcher replace the forecaster itself and keep the information set fixed. It uses **original** [OMNI2 archive bytes](sources.md) under the same historical timing convention. Use the offline policy task if you do not have these files.

## Try the scorer with a reference model

Use the prediction environment in [raw.md](raw.md). The example needs only `omni2_2023.dat`, `omni2_2024.dat` in `cache` and the 2023–26 [parameter pack](weights.json) in `models`. Keep all observations and intermediate products local.

~~~sh
python -B experiments/refresh/entrant.py example forecasts.csv --cache cache --weights models --year 2024 --view h48_24W --learner linear
python -B experiments/refresh/entrant.py score forecasts.csv --cache cache --year 2024 --view h48_24W --out scored
~~~

Expect 2,904 rows and Dst RMSE near 27.343 nT. This simply recovers a published baseline for a leap year. For each horizon and issue the timestamped input consists of one offered history. The reference example makes no test-set fitting calls. Readers without model weights can produce the same schema with their own predictions.

## Enter your algorithm

Install the two packages in [requirements.txt](requirements.txt). Run the following from the repository or extracted kit root. `predict` requires the pinned annual files Y−12 through Y to supply the full training history, including the first issue's previous December. The example implements the fixed training-mean control. Replace the body of `fit` with your estimator.

~~~python
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path("experiments/refresh").resolve()))
from entrant import predict, grade

def fit(year, view, offered, train, targets):
    prior = np.mean(targets, axis=0)
    def one(x):
        return prior.copy()
    return one

predict("cache", 2024, "h48_24W", "mine.csv", fit)
grade("cache", 2024, "h48_24W", "mine.csv", "mine-scores")
~~~

Each year is a new training call. The training and issue arrays use `[Dst, V, density, GSM Bz, |B|]` as rows and the 72 UTC bins with starts `v−97` through `v−26` as columns. `offered` is a Boolean matrix of shape (5,72). The training features have shape (examples,5,72), labels (examples,4). Every unoffered field is NaN, including its potential missingness flag. A NaN at an offered position means a natural gap. The function `one` receives **one** fresh matrix. It must return two finite point estimates (Dst nT and Kp) and two probabilities (entry and occupancy). Predict exclusively from that matrix, the fixed view and the annual training fit. Do not retain additional histories between calls, fit on evaluation examples, use target labels to repair features or consult later records.

[entrant.py](entrant.py) hashes entire input files to authenticate the archive version. It parses held-year predictors only through the last permissible observation and passes a separate copy of the current offered positions to each call. It checks the complete delivered view against the [annual view digest](data/panel/clocks.json). `grade` reads the complete CSV as immutable bytes, checks all keys, then constructs the verification. This is a reproducibility interface for trusted code. Its callbacks do not confine untrusted programs.

## Contract

The header is

~~~text
view,target_utc,issue_utc,last_input_start_utc,fit_cutoff_exclusive,Dst,Kp,entry,occupancy
~~~

Use one view and one year per file. UTC columns take the form `2024-01-04T00:00:00Z`. `target_utc` starts on 4 January at 00 UTC and advances every three hours until the end of the year, ending in September for 2026. `issue_utc` is the latest scheduled issue in the selected view, `last_input_start_utc` is two hours earlier, and `fit_cutoff_exclusive` is 5 December of Y−1 at 00 UTC. These fields are fixed by [the calendar](protocol.md). Supply the complete ordered roster. A miss, duplicated key, extra observation, changed cutoff, non-finite value or invalid probability fails grading. The task scores services that always return four outputs. State any fallback rule and provide its invocation count separately.

`scores.csv` reports each task's loss and the change from each of the three main reference models under 28- and 56-day paired block resampling. Each file covers a single year, so whole-year resampling limits are blank. `within_tolerance` flags an absolute score gap no larger than the numerical tolerance for reproducing that reference, including twice the probability tolerance for a Brier score. Even a narrow interval on such a gap can reflect arithmetic alone. `report.json` records the submission hash and counts predictions with entry probability above occupancy. No correction is applied. A single annual result cannot support a claim about all years.

Use `check_entrant.py receipt.json --cache cache --year 2024` in the experiment directory with adjusted paths to check the training and test identities for every view. The file-only version of this test needs no cache. It also checks the clocks, rejects malformed submissions and changes every withheld or future value on a synthetic input while keeping the permitted input fixed. For a full submission disclose your design date, prior exposure to this open dataset, tuning budget, year list and every failed run.
