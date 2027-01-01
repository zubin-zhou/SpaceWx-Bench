<h1 align="center">SpaceWx-Bench</h1>

<p align="center"><strong>Multimodal space weather forecasting and warnings under operational constraints</strong></p>

<p align="center">7 forecast tasks &nbsp;·&nbsp; 3 service replays &nbsp;·&nbsp; 120 model entries &nbsp;·&nbsp; 104 storms</p>

**Which forecasts improve, which storms get timely warnings, and do service rankings survive missing reports?** SpaceWx-Bench aligns measurements, solar images and bulletins at each forecast deadline. It separates model gains from changes in inputs or scoring dates, then tests competing services under the same outages.

[Hugging Face](https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench) · [Zenodo v1.4.1](https://zenodo.org/records/25744709) · [DOI 10.5281/zenodo.25744709](https://doi.org/10.5281/zenodo.25744709)

[Benchmark preview](paper/SpaceWx-Bench-KDD-2027-preview.pdf) · [Quickstart ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Quickstart.zip) · [Train a model](ml/README.md) · [Documentation](docs/README.md)

| Start here | What you get |
|---|---|
| [Load the dataset](#load-the-dataset) | Use Hugging Face Datasets or the versioned Python loader for benchmark splits. |
| [Evaluate your model](#evaluate-your-model) | Score predictions, inspect event warnings and replay a shared outage. |
| [Reproduce the paper](#reproduce-the-paper) | Check published comparisons offline with one CPU command. |

**Data only?** Skip the clone and use either loader below. For just the four offline comparisons, download [Audit (0.6 MB)](docs/AUDIT.md).

**CLI users** need Python 3.11 and a checkout (about 1 GB to download, including the original kits). Run these commands in a fresh environment. The data wheel is optional for the CLI.

```sh
git clone --depth 1 https://github.com/zubin-zhou/SpaceWx-Bench.git
cd SpaceWx-Bench
python -m pip install numpy==2.2.6
```

<details>
<summary>Limited bandwidth? Download just the files for the CLI examples below (about 80 MiB).</summary>

Use this instead of the full clone above with a recent Git in PowerShell or Bash. Keep the quoted patterns on one line.

```sh
git clone --depth 1 --filter=blob:none --no-checkout https://github.com/zubin-zhou/SpaceWx-Bench.git SpaceWx-lite
cd SpaceWx-lite
git sparse-checkout set --no-cone '/analysis/' '/spacewx/' '/examples/' '/docs/' '/*.py' '/README.md' '/LICENSE*' '/SOURCES.md' '/experiments/' '!/experiments/support/' '/experiments/support/benchmark/' '!/experiments/generalization/' '!/experiments/updates/' '/tools/' '/kits/SpaceWx-Bench-Decisions.zip' '/kits/SpaceWx-Audit.zip' '/kits/SpaceWx-Warnings.zip' '/kits/SpaceWx-Bench-Frozen.zip'
git checkout
python -m pip install numpy==2.2.6
```

This covers the D7 example, both warning services, joint replay and the three standard reproduction studies. To fetch the remaining files for other studies, run `git sparse-checkout disable`.

</details>

## Load the dataset

**Already cloned the repository?** From its root, [open a forecast split](docs/UNIFIED.md) without installing the data wheel or Hugging Face Datasets.

```python
import spacewx
d = spacewx.open_task("D7")
print(len(d.train), len(d.val), len(d.test))  # 5816 5312 9664
```

**Hugging Face Datasets.** Install `datasets` in your data environment, then select a configuration from the [dataset card](https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench).

```python
from datasets import load_dataset
data = load_dataset("Zubin-Zhou/SpaceWx-Bench", "D5")
```

**Python loader.** The 1.4.1 wheel loads six forecast tasks and all three replay query sets offline. It includes SUVI images for D5 and D6 and 92 SWPC files for R1. D2 and optional R1 input reconstruction fetch OMNI2 from NASA SPDF on first use and verify the files before caching. Kyoto Dst observations are not redistributed. Keep the cache private. Auxiliary studies use separate provider downloads.

Download the same wheel from [Hugging Face](https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench/resolve/main/spacewx_bench-2026.12.29.post2-py3-none-any.whl) or [Zenodo](https://zenodo.org/api/records/25744709/files/spacewx_bench-2026.12.29.post2-py3-none-any.whl/content). If either host rate-limits downloads, use the other. With Python 3.11 or 3.12, run the following command in the download directory.

~~~sh
python -m pip install ./spacewx_bench-2026.12.29.post2-py3-none-any.whl
~~~

~~~python
from spacewx_bench import load_dataset, load_replay
d = load_dataset("D5", suvi=True)
print(len(d.train), len(d.val), len(d.test))
r = load_replay("R1")
print(r["entry"])
~~~

For an annual fold use `load_dataset("D2", fold=2025)`. To prepare observations for the R1 refit use `load_replay("R1", inputs=True)["observations"]`. The pinned GitHub kits below retain their original download steps.

## Evaluate your model

Run from the repository root. Use a fresh output path each time.

```sh
python -m spacewx list
python -m spacewx evaluate D7 --model examples/example.py --out run
python -m spacewx evaluate D7 --submission run/predictions --out check
```

For D7, read `run/scores/scores.csv` for held-out scores and `run/selection.json` for validation results. Replace the [example](examples/example.py) with your own Python file or [submit predictions](docs/FORECAST.md). D4–D7 work offline. D1–D3 require local calendars. The GitHub CLI uses `spacewx`. The 1.4.1 data loader uses `spacewx_bench`.

**[Evaluate storm and flare warnings](docs/WARNING-API.md)** and **[replay a shared outage](docs/JOINT.md)** with the same predictions.

```sh
python -m spacewx warning both --model examples/example.py --out demo_warnings
python -m spacewx joint --storm demo_warnings --flare demo_warnings --out shared
```

For your own model, copy the example to a trusted file and pass its path to `--model`. Forecast scoring calls `candidates(task)`. Warning evaluation calls `fit(service, train, validation)` for each service. A D7 prediction file alone cannot score the replacement bulletins needed during outages.

Open `demo_warnings/warnings.csv` for hits, gains, losses and false alarms. Compare the intact archive, outage and single-edition repairs in `shared/joint.csv`. Check `shared/scenario.json` for the models used. Omitting both `--storm` and `--flare` selects the reference services (linear and latest).

## Reproduce the paper

From the checkout root, run the three standard CPU checks offline. Choose a new output folder.

```sh
python -m spacewx reproduce --list
python -m spacewx reproduce all --out results
```

| Run individually instead of `all` | Open first under `results/` |
|---|---|
| [audit](docs/AUDIT.md) | `audit/table7b.csv` for coverage at matched false-alarm costs |
| [frozen](docs/FROZEN.md) | `frozen/r1_no_dst/policy.csv` for storm coverage and false hours |
| [warnings](docs/WARNINGS.md) | `warnings/table9.csv` for model choice and `warnings.log` for the Brier interval |

For example, run `python -m spacewx reproduce audit --out audit_check`. Each run verifies the bundled ZIPs, extracts them temporarily and writes a log per study. A completed run writes `run.json` with versions, checksums and commands. The original ZIPs stay unchanged.

`all` covers these three standard studies. For extended checks run `warnings --full` (four sets of 10,000 outage calendars) or `frozen --full` (110 annual service pairs) in place of `all`. Use [the reproduction map](docs/REPLAY-MAP.md) for refits and other studies. Match by experiment name across paper versions.

<details>
<summary>Standalone ZIPs, original commands and additional studies</summary>

[Provider downloads](PROVIDERS.md) are required for the optional historical extensions (early DAYTDF, cross-archive F10.7 and British electricity). Restore those inputs locally before running the affected studies.

**[Four offline comparisons](docs/AUDIT.md)** · [Download the CPU kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Audit.zip). Recompute pair robustness (Table 8), solar flux errors (Figure 3), storm alerts (Table 4) and 35 matched costs (Table 7B) with one command. Use experiment names for earlier previews.

**[Storm depth and shared warnings](docs/WARNINGS.md)** · [CPU replay ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Warnings.zip). In the extracted folder install NumPy with `python -m pip install -r requirements.txt` and run `python run.py --full`. Recompute the 22-storm comparison, choose between services and replay 10,000 calendars per outage design. The offline run uses event scores for storm depth. The guide also shows how to rescore with NASA observations.

[Historical D6 and D2 panels](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Historical.zip) · [Match a result to its command](docs/REPLAY-MAP.md). The warning study uses archived wind without Dst for R1. The benchmark preview also reports a fit with provisional Dst.

Extract each ZIP separately. Use Python 3.11 and run the commands in the extracted folder. For Physics, Frozen and Checks, install dependencies with `python -m pip install -r requirements.txt`. Use a fresh output directory for each run.

| Question | Download and command | Expected result |
|---|---|---|
| Can we separate the leading forecasts? | [Start](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip) · `python analysis/roster/compare.py` | 580 of 1,190 pairs differ after Holm correction. No top pair separates in any of the seven tasks. |
| Does magnetic position improve radio flux forecasts? | [Physics](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Physics.zip) · `python run.py --out results` | MAE falls from 9.934 to 9.354 sfu across 981 forecasts (5.8%). The 2023 interval includes zero. |
| Which storms receive timely warnings? | [Frozen](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/b3a9cea218f0059564f8d70ba9d6b565ec240fb7/kits/SpaceWx-Bench-Frozen.zip) · `python run.py --out results --all-pairs` | Without Dst, History saves 300 false-alarm hours and covers three fewer storms. With provisional Dst it saves 183 hours and covers one more. |
| What if both services lose the same files? | [Start](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip) · `python wxbench.py coverage --solve` | With provisional Dst the two-run coverage margin ranges from −6 to +5 storms. |
| Do frozen encoders with one SUVI band improve on scalar history? | [Checks](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Checks.zip) · Generate features locally as described in the ZIP, then run `python verify_results.py results --encoders` | Table 26 gives 9.927 and 9.950 sfu for Surya and SDOFMv2. Neither clearly improves on 9.901 sfu. |
| Does using all nine AIA bands change the result offline? | [AIA ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-AIA.zip) · `python audit.py` checks the published summary. Follow the linked protocol for a full refit. | [Section 4.3 and F.4](docs/AIA.md) · 939 common dates. The one-band and nine-band MAEs are 9.744 and 9.789 sfu with separate penalties. Joint selection reverses their order. |

</details>

[Dataset map](docs/DATA_CARD.md#dataset-map) · [Reproduce a result](docs/REPLAY-MAP.md) · [Citation](#citation) · [Terms](#data-and-licensing)

[![In situ data, bulletins and GOES SUVI images feed seven forecast tasks. D7, D6 and D5 lead to storm, flux and flare replays under the same missing files.](paper/illustrations/replay-map.png)](paper/SpaceWx-Bench-KDD-2027-preview.pdf#page=2)

Retrospective scores measure forecast skill on archived data. Replays add operational deadlines, fallbacks and shared outages. The [Frozen kit](docs/FROZEN.md) scores both versions of the archived NOAA wind replay (**Proxy**). Read `r1_no_dst/` for the warning study and the output root for the original fit with provisional Kyoto Dst. Neither feed establishes live receipt times.

<details>
<summary>More examples, diagnostics and specialist kits</summary>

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

[All seven tasks and 13 folds](docs/UNIFIED.md) · [Runnable example](spacewx/index_example.py) · [Source terms](SOURCES.md)

D1–D3 require local calendars. D4–D7 load offline. The loader preserves missing rows and withholds test labels. Use `python -m spacewx.index_example D5 --suvi` to check image coverage. Auxiliary studies require [separate provider inputs](PROVIDERS.md).

## Run your first forecast

[Preview the Quickstart notebook](quickstart/Quickstart.ipynb)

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

Each row is a forecast request. Fit on `train`, tune on `val` and preserve `test` order. Test labels are withheld. See the [feature and split guide](docs/ML.md).

</details>

## Diagnose your model

[Download diagnose.py](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/tools/diagnose.py) · [Use your own adapter or CSV](docs/DIAGNOSTICS.md)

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

**Need all seven tasks?** Read the provider terms below, then run `python start.py --all` inside Quickstart. It fetches the [Inputs archive](docs/INPUTS.md) (1.53 MB, D3), 92 monthly SWPC files directly from NASA CCMC/ISWA and up to 17 version-matched NASA OMNI2 files (48 MB). Use `python start.py --check-inputs` to fetch and verify inputs without training. Keep the observation cache private.

[All downloads and requirements](docs/ML.md) · [Use your own model](docs/guides/model.md) · [Find a figure or table](paper/README.md) · [Verify the 63 to 264 hours saved](paper/table8a/README.md)
</details>

## What the benchmark measures

Seven forecasting tasks cover **67,028 scheduled requests**. Primary scores use **23,489 verified requests**. Three replays turn forecasts into decisions under fixed deadlines and missing reports.

| Task | Forecast target | Inputs | Primary score | Verified calls |
|---|---|---|---|---:|
| D1 | Solar wind magnetic field strength | Wind field and plasma observations | 72 h · RMSE | 671 |
| D2 | Geomagnetic Dst index | OMNI2 and Kyoto Dst | 24 h · RMSE | 8,760 |
| D3 | Radial solar wind speed across missions | Parker Solar Probe, Solar Orbiter and JPL trajectories | 24 h · orbit-weighted RMSE | 768 |
| D4 | Kp ≥ 5 in a three-hour interval | NOAA outlooks and Kp records | Third update · Brier | 4,840 |
| D5 | X1 or stronger flare on a UTC day | NOAA outlooks and flare catalogs | Third update · Brier | 598 |
| D6 | Daily F10.7 radio flux | NOAA radio flux reports | 21, 45 and 69 h · MAE | 3,012 |
| D7 | Probability of Kp ≥ 5 | Kp outlooks and measurement history | 24 h · Brier | 4,840 |

| Replay | Forecast | Question |
|---|---|---|
| R1 | D7 | Which storms receive a first warning, how early, and at what false alarm cost? |
| R2 | D6 | How does a missing report affect errors across forecasts that reuse it? |
| R3 | D5 | Which flare days receive a warning across successive updates? |

The [solar and wind comparisons](docs/PHYSICS.md) test what location adds beyond scalar history. On 981 radio forecast issues, an HMI magnetic position correction lowers mean absolute error by **5.8%** with missing inputs included. A separate 2023 interval spans zero. SUVI supports scoring and refitting. LASCO C2 supplies a separate historical storm diagnostic.

### Why count storms?

One storm can trigger several correct forecasts. In the benchmark preview **with provisional Dst**, adding observations at a fixed validation budget yields eight fewer timely hits but nine fewer repeats.

<p align="center"><img src="paper/illustrations/storm-overlap.png" width="515" alt="Of 104 storms, both services warn of 23 and neither warns of 68. History gains seven storms and loses six relative to Bulletin, a net gain of one."></p>

| Service | Timely intervals | Repeat hits | Storms warned | False alarm hours |
|---|---:|---:|---:|---:|
| Bulletin | 64 | 35 | 29 | 1,080 |
| History | 56 | 26 | 30 | 897 |

**Seven gains and six losses** give a net change of one storm (paired 95% interval, −7 to +10). In the [R1 replay without Dst](docs/FROZEN.md), History covers 26 storms to Bulletin’s 29 and saves 300 false-alarm hours. D2 still uses retrospective Dst.

## Work from a checkout

Use this route to inspect the code or run several workflows. For the tutorial alone, download Quickstart above.

```sh
git clone --depth 1 https://github.com/zubin-zhou/SpaceWx-Bench.git
cd SpaceWx-Bench
python wxbench.py coverage
```

| Start here | What you will find |
|---|---|
| [Walkthrough](START-HERE.md) · [Quickstart](quickstart/) | First run, scoring and examples |
| [Adapters](examples/) · [Python API](spacewx/) | Build a model or submit predictions |
| [Hugging Face](https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench) · [Zenodo v1.4.1](https://zenodo.org/records/25744709) · [DOI 10.5281/zenodo.25744709](https://doi.org/10.5281/zenodo.25744709)

[Paper](paper/) · [Analysis](analysis/) · [Studies](experiments/) | Results, evidence and supporting experiments |
| [Kits](kits/) · [Research tools](analysis/tools/) · [Tests](tests/) | Standalone packages, advanced commands and checks |

See the [task guide](docs/TASKS.md#commands-and-compatibility) for replay IDs and compatible commands.

## Citation

**Paper** · SpaceWx-Bench: A Multimodal Benchmark for Space Weather Forecasting and Warning under Operational Constraints

Use **Cite this repository** on GitHub to copy a BibTeX or APA citation from [CITATION.cff](CITATION.cff). Include the commit you ran and credit the [original data providers](SOURCES.md).

## Data and licensing

**Data rights.** The [MIT License](LICENSE) covers project code only. Keep provider notices with all copies, including nested archives. GFZ Kp is CC BY 4.0. The GitHub Quickstart full build retrieves 92 SWPC and 17 OMNI2 files at source. [R1 refits](docs/OFFLINE.md) rebuild the hourly arrays locally. Keep these inputs private. Kyoto Dst excludes commercial use.

* **Belgian forecasts.** Locally restored Records tables B01 and B13 contain parsed values from [SIDC, RWC Belgium, Royal Observatory of Belgium](https://www.sidc.be/spaceweatherservices/managed/services/applications/archive/). Under the [ROB policy](https://www.astro.oma.be/common/internet/en/data-policy-en.pdf), use these data only for private, educational or scientific purposes. Include the project name and source URL on every copy and publication. Commercial use requires prior express written consent from the Director General of ROB.
* **Solar Orbiter.** Inputs and Offline include six unchanged [NASA SPDF COHO hourly files](https://omniweb.gsfc.nasa.gov/coho/form/solo.html) (2020–2025). Credit the ESA/NASA Solar Orbiter mission, SWA/PAS and MAG teams, NASA SPDF and HelioWeb. [SPDF policy](https://spdf.gsfc.nasa.gov/data_use_policy.html) has exceptions. See the [instrument credits and DOIs](SOURCES.md#spdf-data-citations) and [ESA terms](https://www.cosmos.esa.int/web/esdc/terms-and-conditions). Preserve attribution and use these files for noncommercial research.

[Full source credits](SOURCES.md) · [Code license](LICENSE) · [Report a correction](docs/RELEASE.md)
