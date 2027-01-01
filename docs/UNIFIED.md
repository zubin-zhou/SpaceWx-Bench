# Train, validate and test on the registered calendars

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

Use a current checkout from the repository root with Python 3.11 and NumPy 2.2.6. The standalone Quickstart ZIP has its own earlier array interface. This API does not download data. Read the [source terms](../SOURCES.md) before preparing a calendar. Keep all caches, exports and generated features outside the checkout.

## One fold

```python
import spacewx

ds = spacewx.open_task("D7")  # KP remains an alias
for part in (ds.train, ds.val, ds.test):
    print(part.split, part.x.shape, part.columns)
assert ds.test.y is None and ds.test.weight is None
print(ds.train.modality_columns)
print(next(ds.test.index_rows()))
```

D7 has 5,816 training, 5,312 validation and 9,664 scheduled test rows. Forecast rows can share a target. The counts do not imply that every outcome is verified. D7 uses an upstream probability, a Kp bulletin value in thirds and a lead. The 24 h and 48 h calls are both retained.

Each partition exposes the original arrays, issue and target times, group and weights. The matrix `x` retains NaNs. Integer indexing fills missing features with zero and returns a Boolean `mask`, the original row `index` and a stable `sample_id`. Only training and validation items include `y` and `weight`. The optional PyTorch interface uses the same items.

```python
batch = next(iter(ds.train.loader(batch_size=64, shuffle=True, seed=0)))
print(batch["x"].shape, batch["mask"].shape)
```

Fit preprocessing on training rows only. Keep all test predictions in their original order. Test shuffling is disabled. A sample ID encodes the task, D3 direction where applicable, issue, target and group. Use the task, fold, split and sample ID together to track membership. A decision can recur in another annual fold.

## All seven tasks

| Task | Base input | Choose a fold |
|---|---|---|
| D1 | 24 lags of four Wind variables | 2023, 2024, 2025, 2026 |
| D2 | 24 lags of five OMNI2 variables | 2023, 2024, 2025 |
| D3 | 24 radial speed lags | psp-to-solo-grid, solo-to-psp-grid |
| D4 | Kp bulletin updates and schedule | fixed |
| D5 | Flare bulletin updates and schedule | fixed |
| D6 | Flux history, forecast, reserve and lead | fixed |
| D7 | Upstream model output, Kp bulletin and lead | fixed |

D4–D7 work from the checkout. For D1–D3, use the [CPU environment](START.md) and [input instructions](ACCESS.md). Reuse prepared calendars when available. The following preparation example requires local source directories for all three tasks. Replace the paths with your own. Only the calendar directory is passed to the loader.

```sh
python experiments/development/input_plan.py --tasks D1 D2 D3 --local-only --d1 ../observations/D1/wind --d2 ../observations/D2 --d3 ../observations/D3 --prepare ../calendars
```

```python
from pathlib import Path
import spacewx

root = Path("../calendars")
d1 = spacewx.open_task("D1", calendar=root / "D1", fold=2023)
for task in ("D1", "D2", "D3", "D4", "D5", "D6", "D7"):
    cal = root / task if task in ("D1", "D2", "D3") else None
    for fold in spacewx.iter_folds(task, calendar=cal):
        print(task, fold.fold, len(fold.train), len(fold.val), len(fold.test))
```

The [13 registered folds](../experiments/resource/manifest.csv) retain their original gaps, label cutoffs, orbit weights and clocks. D1 and D2 validate on the preceding year. D3 holds out the last fifth of source orbits, rounded up, and tests on the other spacecraft. Use the existing [submission and scoring workflow](DATASETS.md) for official results. The original `load_dataset` and `load_split` interfaces still use KP internally.

## Images and modality indices

```python
import spacewx

ds = spacewx.open_task("D5", modalities=("base", "suvi"))
part = ds.test
i = int(part.suvi_mask.nonzero()[0][0])
print(part[i]["suvi"].shape, part.image_frames(i)[0]["key"])
assert len(part) == 4840 and int(part.suvi_mask.sum()) == 591
```

The loader checks the tile and frame digests in the [Images archive](../kits/SpaceWx-Bench-Images.zip). To use an extracted copy, set `assets` to the inner directory containing suvi.npz and frames.jsonl. A missing or changed archive raises an error. No auxiliary image downloads are needed.

Each available tile has shape (3, 32, 32) in 195, 94 and 131 Å order. The lookup uses task, split and exact issue UTC. The last archive timestamp plus 15 minutes must precede issue, and the earliest frame end must be less than 24 hours old. These are retrospective availability rules. Actual receipt times are unknown.

D5 development uses the third header update (`header/2`). Of its 605 test rows, 591 have tiles. D6 checks each of the 21, 45 and 69 h groups separately. Each has 968 available tiles among 1,004 test rows. A tile may serve several leads. The loader keeps every row. A missing tile returns zeros with `suvi_mask=False`. Use the base forecast for fallback. The index uses −1 for a missing eligible tile and −2 for rows outside the image protocol. Never use negative indices to select real pixels.

R1, R2 and R3 have separate [service calendars](TASKS.md) derived from D7, D6 and D5. In particular, R3 checks the actual update time and may reuse an earlier image. Do not infer its availability from the D5 development mask.

```sh
python -m spacewx.index_example D5 --suvi --out ../private-index
python -m spacewx.index_example D3 --calendar ../calendars/D3
```

The [example](../spacewx/index_example.py) writes decisions.csv and modalities.csv under each task, fold and split when given a fresh output directory. The first records schedule keys and membership. The second identifies base columns, valid values and individual image channels with NOAA keys, digests and timestamps. Read masks as strings in column order to preserve leading zeros. A decision cutoff does not establish a source receipt time. No test labels or image pixels are written. Keep the indices local. The [optional historical and image studies](../PROVIDERS.md) are not loaded.

## Regression checks

```sh
python -m spacewx.test_unified
python -m spacewx.test_unified --calendars ../calendars --out ../private-refit
```

The first command checks D4–D7 and the image joins. The second checks all 13 folds and runs the existing weighted ridge selection and scoring workflow. Use a new output directory. Compare prediction and score files within the same locked environment. This check covers the reference fits, not every model in the paper.
