# Extended workflows and standalone kits

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

[Back to the main guide](../README.md)

## Standalone kits

[Provider downloads](../PROVIDERS.md) are required for the optional historical extensions (early DAYTDF, cross-archive F10.7 and British electricity). Restore those inputs locally before running the affected studies.

**[Four offline comparisons](../docs/AUDIT.md)** · [Download the CPU kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Audit.zip). Recompute pair robustness (Table 8), solar flux errors (Figure 3), storm alerts (Table 4) and 35 matched costs (Table 7B) with one command. Use experiment names for earlier previews.

**[Storm depth and shared warnings](../docs/WARNINGS.md)** · [CPU replay ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Warnings.zip). In the extracted folder install NumPy with `python -m pip install -r requirements.txt` and run `python run.py --full`. Recompute the 22-storm comparison, choose between services and replay 10,000 calendars per outage design. The offline run uses event scores for storm depth. The guide also shows how to rescore with NASA observations.

[Historical D6 and D2 panels](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Historical.zip) · [Match a result to its command](../docs/REPLAY-MAP.md). The warning study uses archived wind without Dst for R1. The benchmark preview also reports a fit with provisional Dst.

Extract each ZIP separately. Use Python 3.11 and run the commands in the extracted folder. For Physics, Frozen and Checks, install dependencies with `python -m pip install -r requirements.txt`. Use a fresh output directory for each run.

| Question | Download and command | Expected result |
|---|---|---|
| Can we separate the leading forecasts? | [Start](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip) · `python analysis/roster/compare.py` | 580 of 1,190 pairs differ after Holm correction. No top pair separates in any of the seven tasks. |
| Does magnetic position improve radio flux forecasts? | [Physics](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Physics.zip) · `python run.py --out results` | MAE falls from 9.934 to 9.354 sfu across 981 forecasts (5.8%). The 2023 interval includes zero. |
| Which storms receive timely warnings? | [Frozen](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/b3a9cea218f0059564f8d70ba9d6b565ec240fb7/kits/SpaceWx-Bench-Frozen.zip) · `python run.py --out results --all-pairs` | Without Dst, History saves 300 false-alarm hours and covers three fewer storms. With provisional Dst it saves 183 hours and covers one more. |
| What if both services lose the same files? | [Start](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip) · `python wxbench.py coverage --solve` | With provisional Dst the two-run coverage margin ranges from −6 to +5 storms. |
| Do frozen encoders with one SUVI band improve on scalar history? | [Checks](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Checks.zip) · Generate features locally as described in the ZIP, then run `python verify_results.py results --encoders` | Table 26 gives 9.927 and 9.950 sfu for Surya and SDOFMv2. Neither clearly improves on 9.901 sfu. |
| Does using all nine AIA bands change the result offline? | [AIA ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-AIA.zip) · `python audit.py` checks the published summary. Follow the linked protocol for a full refit. | [Section 4.3 and F.4](../docs/AIA.md) · 939 common dates. The one-band and nine-band MAEs are 9.744 and 9.789 sfu with separate penalties. Joint selection reverses their order. |

## Load train, validation and test data

In a current checkout with Python 3.11 and NumPy, run the following from the repository root.

```python
import spacewx

ds = spacewx.open_task("D7")
print(ds.train.x.shape, ds.val.x.shape, ds.test.x.shape)
# (5816, 3) (5312, 3) (9664, 3)
flare = spacewx.open_task("D5", modalities=("base", "suvi"))
print(flare.test.suvi_mask.sum())  # 591 eligible tiles
```

[All seven tasks and 13 folds](../docs/UNIFIED.md) · [Runnable example](../spacewx/index_example.py) · [Source terms](../SOURCES.md)

D1–D3 require local calendars. D4–D7 load offline. The loader preserves missing rows and withholds test labels. Use `python -m spacewx.index_example D5 --suvi` to check image coverage. Auxiliary studies require [separate provider inputs](../PROVIDERS.md).

## Run your first forecast

[Preview the Quickstart notebook](../examples/quickstart/Quickstart.ipynb)

1. Extract the ZIP. Open a terminal in the folder containing `Quickstart.ipynb`.
2. Use Python 3.11 or 3.12 with pip. No GPU, repository clone or data provider account is needed.
3. Run the example. It installs NumPy locally if needed, prepares D4–D7 and fits a storm probability model.

```sh
python start.py
```

**Expected output** for the 24-hour tutorial

```text
D7 storm probability | 4840 verified forecasts at 24 h | Brier loss 0.044863 (lower is better)
```

The paper's D7 ridge reference scores **0.044433**. The tutorial fits a different model.

<details>
<summary><strong>Load the arrays in Python</strong></summary>

Run this in the same extracted folder after the example.

```python
from spacewx_data import load_dataset

data = load_dataset("D7")
print(data.train.x.shape)  # (5816, 3)
print(data.train.columns)
```

Each row is a forecast request. Fit on `train`, tune on `val` and preserve `test` order. Test labels are withheld. See the [feature and split guide](../docs/ML.md).

</details>

## Diagnose your model

[Download diagnose.py](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/tools/diagnose.py) · [Use your own adapter or CSV](../docs/DIAGNOSTICS.md)

With Python 3.11, run these commands in the folder containing the script. The first run downloads and checks the frozen Starter ZIP (55 MB). The second reuses it offline. No GPU or provider account is needed.

```sh
python -m pip install numpy==2.2.6
python diagnose.py D7 --fetch --out storms
python diagnose.py D6 --out flux
```

Open **storms/report.html** to compare warnings at equal validation budgets, inspect gained and lost storms and replay the same missing files. Open **flux/report.html** to compare errors inside and outside the training range. In a checkout, use `python tools/diagnose.py` and omit `--fetch`.

## Choose a workflow

Download just the kit you need. Extract each kit into its own folder. For Frozen, R1 Wind, ML, Images, Physics and Offline, install dependencies with `python -m pip install -r requirements.txt` inside that folder first.

| Goal | Download | Python | Run inside the extracted folder |
|---|---|---|---|
| Check paper rankings and storm warnings | [Frozen · 8 MB](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Frozen.zip) | 3.11 | `python run.py --out results --all-pairs` |
| Train a PyTorch model on CPU | [ML · 56 MB](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-ML.zip) | 3.11 | `python train.py` |
| Evaluate SUVI and score stored LASCO C2 forecasts | [Images · 42 MB](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Images.zip) | 3.10 on Linux | `python run.py --out results` |
| Check model selection, HMI and wind data ages | [Physics · 5.27 MB](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Physics.zip) | 3.11 | `python run.py --out results` |
| Test wind cutoffs without Dst | [R1 Wind · 0.5 MB](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-R1-Wind.zip) | 3.11 | `python run.py --out results` |
| Refit D3 and the wind-only R1 control (NASA access for R1) | [D3 and R1 · 55.5 MB](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Offline.zip) | 3.11 | `python run.py` |
| Check storm counts without dependencies | [Starter · 55 MB](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip) | 3.11 | `python wxbench.py coverage` |

**Need all seven tasks?** Read the [provider terms](../SOURCES.md), then run `python start.py --all` inside Quickstart. It fetches the [Inputs archive](../docs/INPUTS.md) (1.53 MB, D3), 92 monthly SWPC files directly from NASA CCMC/ISWA and up to 17 version-matched NASA OMNI2 files (48 MB). Use `python start.py --check-inputs` to fetch and verify inputs without training. Keep the observation cache private.

[All downloads and requirements](../docs/ML.md) · [Use your own model](MODEL.md) · [Find a figure or table](../paper/README.md) · [Verify the 63 to 264 hours saved](../paper/table8a/README.md)

## Why count storms?

One storm can trigger several correct forecasts. In the benchmark preview **with provisional Dst**, adding observations at a fixed validation budget yields eight fewer timely hits but nine fewer repeats.

<p align="center"><img src="paper/illustrations/storm-overlap.png" width="515" alt="Of 104 storms, both services warn of 23 and neither warns of 68. History gains seven storms and loses six relative to Bulletin, a net gain of one."></p>

| Service | Timely intervals | Repeat hits | Storms warned | False alarm hours |
|---|---:|---:|---:|---:|
| Bulletin | 64 | 35 | 29 | 1,080 |
| History | 56 | 26 | 30 | 897 |

**Seven gains and six losses** give a net change of one storm (paired 95% interval, −7 to +10). In the [R1 replay without Dst](../docs/FROZEN.md), History covers 26 storms to Bulletin’s 29 and saves 300 false-alarm hours. D2 still uses retrospective Dst.


## Work from a checkout

Use this route to inspect the code or run several workflows. For the tutorial alone, use the [Quickstart notebook](../examples/quickstart/Quickstart.ipynb).

```sh
git clone --depth 1 https://github.com/zubin-zhou/SpaceWx-Bench.git
cd SpaceWx-Bench
python wxbench.py coverage
```
