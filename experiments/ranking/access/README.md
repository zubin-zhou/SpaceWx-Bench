# From one missed update to a scored PyTorch forecast

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

An operator updates either solar wind (W) or Earth's magnetic response (D). Both already have the same 48 h history. At 24 h the wind service might have to reuse its old forecast (O). **If it misses the same number of deadlines, does it matter which ones?** Try the first command from the repository or extracted kit root. Write to fresh paths. No network access is needed for scoring.

## 1. Change the rule on real dates

~~~sh
python -IBS experiments/access/start.py
python -IBS experiments/access/start.py --when bz --years 1997 2025
~~~

The default uses a disturbance already visible in the older window. Expect 2,710 fallbacks among 18,475 midnight targets. For presence the policy costs **1.433** more than uniform loss at the same annual counts, in thousandths of Brier score. For entry the difference is −0.188. Neither event ranking changes in this example. Edit `policy(old)` in [start.py](start.py) or use `either`, `both` or `never` as illustrative alternatives. Only two bits from the older window enter the example. This is an outage simulation. An operational policy for choosing a stream would have a different action set.

[Design](DESIGN.md) · [Interpretation, uncertainty and units](RESULTS.md) · [Daily differences](data/days.csv) · [Every year and control](results/mechanisms.csv) · [Sources and conditions](../../updates/refresh/sources.md)

For a fresh calculation from the included analysis data, use CPython 3.11 x86-64 on Linux or Windows in an empty environment. A local wheel mirror works with `--no-index --find-links WHEELS`.

~~~sh
python -m pip install --only-binary :all: --require-hashes --no-deps -r experiments/refresh/requirements.txt
python -IB experiments/access/replay.py checked
python -IB experiments/access/check.py checked
~~~

Expected final line includes 324 scenarios, 36 activity bands and 24 model bands. The second program uses circular correlations and separate bootstrap arithmetic. The release supplies the table digests in [inputs.json](inputs.json). The small day file has dates, two activity flags, two gap flags and four **loss differences**. A gap means at least one missing wind value. No raw Dst, Kp, hourly wind, arrival logs or individual point errors are supplied.

## 2. Bring a network

Use a **separate** environment with PyTorch, NumPy and threadpoolctl. The reference fit ran on Linux CPU with Python 3.10.19, PyTorch 2.4.1, NumPy 1.26.4 and threadpoolctl 3.6.0. Use the platform's compatible PyTorch wheel. Other builds can change fitted values.

~~~sh
python -m pip install torch==2.4.1 numpy==1.26.4 threadpoolctl==3.6.0
python -IB experiments/access/test_entry.py
~~~

This smoke test uses **synthetic** examples, fits two architectures, tests withheld fields, checks annual embargoes, and exercises three scalar shapes. It produces no historical score. See [patch.py](patch.py) for a complete network, training loop and issue-by-issue export.

For an actual 2024 fit use `omni2_2012.dat` through `omni2_2024.dat` from the pinned [OMNI2 edition](../../updates/refresh/years.json). The first file supplies the December history. Keep all provider data and prediction folders private. Follow [provider terms](../../updates/refresh/sources.md). The [NASA directory](https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/) can change. The preflight lists **every** missing or changed file and its required digest. A newer vintage does not qualify. Use section 1 if the files are unavailable.

~~~sh
python -IBS experiments/access/inventory.py cache --year 2024
python -IB experiments/access/patch.py --cache cache --year 2024 --out fit2024
~~~

In `fit2024` look for 2,904 rows in `mean.csv` after its header, then `scores/scores.csv` and `scores/report.json`. The latter counts impossible probability orders. Reference RMSE for Dst is 27.343 nT rounded. Each year is a new fit. Repeat with 2022, 2023 and 2025 and separate `fitYYYY` directories for the pooled comparison. The four fits together require the sixteen annual files for 2010–25. No GPU, model download or image archive is needed.

### A minimal replacement

Run Python from the root. The example below is for a development experiment, outside the published three-seed comparison.

~~~python
from pathlib import Path
import sys
sys.path.insert(0, str(Path("experiments/access").resolve()))
import torch
import patch as p
from entrant import predict, grade

p.configure()
train, val, scale = p.development("cache", 2024)
xb, yb = next(iter(torch.utils.data.DataLoader(train, batch_size=32)))
assert xb.shape == (32, 48, 10) and yb.shape == (32, 4)
# Choose settings with train and val only, then use the full legal fit.
def factory(year, view, offered, x, y):
    def model():
        return torch.nn.Sequential(torch.nn.Flatten(), torch.nn.Linear(480, 4))
    one, log = p.fit(x, y, seed=11, model=model)
    return one

predict("cache", 2024, p.VIEW, "mine.csv", factory)
grade("cache", 2024, p.VIEW, "mine.csv", "mine-scores")
~~~

The development split uses data from year Y−11 through the training cutoff before 5 December of Y−2. Validation starts on 4 January of Y−1 and ends before the cutoff on 5 December of Y−1. Each training label must clear its four-hour release delay. The final fit uses the full legal training grid with normalization recomputed on that grid. Test starts on 4 January of Y. Training data may include previously tested years in later fits. Never tune on published test scores.

Inputs at each hour are normalized Dst, speed, density, GSM Bz and field magnitude, then five observed bits. Only the old half has Dst. Unavailable values contribute zero after centering. The network returns two standardized predictions and two logits. At inference `predict` hands it one offered history at a time. `grade` validates the complete file before joining outcomes. See the [key and clock contract](../../updates/refresh/entry.md). Do not infer receipt from the retrospective availability mask.

**Earlier scalar D1, D2 and D3 tasks.** Generate folds using the [scalar guide](../../support/examples/fit). In Python 3.11 use `scalar.sessions(directory, task)` in [scalar.py](scalar.py) to obtain a fold key, two loaders and an unlabelled issue iterator. It reserves the last fifth of ordered training examples and removes training labels reaching the first validation input. Batches contain features with availability bits, targets and normalized within-split weights. Respect the transfer direction and the weights. Use `benchmark.folds.predict` for the official CSV. These are separate scalar calendars.

## 3. Rebuild the archive check

With the 1974–2025 pinned files, all seven [tree packs](../../updates/refresh/raw.md) in `models`, the four fit folders above under `runs`, and the [prediction environment](../../updates/refresh/prediction.txt), run

~~~sh
python -IB experiments/access/derive.py --cache cache --models models --trained runs --out rebuilt
python -IB experiments/access/audit_raw.py --cache cache --models models --trained runs --data rebuilt
~~~

The second path parses hours afresh, walks stored trees, reconstructs both events and checks the blocks of all three seeds plus their mean. Compare `rebuilt/days.csv` and `rebuilt/patch.csv` numerically to their published counterparts. The archived [audit](data/raw-audit.json) used the same original tabular parameters and seals directly. Reissued tree probabilities may differ at floating-point precision. Scores, not byte identity across PyTorch releases, are the comparison target. [Original task](../../updates/refresh/README.md) · [MIT](../../../LICENSE)
