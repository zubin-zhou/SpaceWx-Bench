<h1 align="center">SpaceWx-Bench</h1>

<p align="center"><strong>Multimodal space weather forecasting and warnings under operational constraints</strong></p>

<p align="center">7 forecast tasks &nbsp;·&nbsp; 3 service replays &nbsp;·&nbsp; 120 model entries &nbsp;·&nbsp; 104 storms</p>

[Hugging Face](https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench) · [Zenodo v1.4.1](https://zenodo.org/records/25744709)

[Paper preview](paper/SpaceWx-Bench-KDD-2027-preview.pdf) · [Quickstart ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Quickstart.zip) · [Train a model](examples/ml/README.md) · [Documentation](docs/README.md)

## Do more accurate forecasts give people more time to prepare?

SpaceWx-Bench combines solar images, spacecraft and ground measurements, and operational bulletins across **seven forecasting tasks**. Three historical replays trace forecasts to the first warning for each storm or flare day and test how missing reports affect radio flux forecasts.

[Load data](#load-the-dataset) · [Evaluate a model](#evaluate-your-model) · [Reproduce results](#reproduce-the-paper)

![Seven tasks span the Sun, solar wind and Earth. Storm and flare services share a NOAA outlook. The radio replay uses separate reports.](paper/illustrations/overview-bench.png)

*D marks a forecast task and R a replay. The solar image (NOAA GOES-18 SUVI, 1 Feb 2025) and magnetic field trace (NASA Wind, 24 hourly samples before 2 Jan 2025) illustrate separate inputs. Flow and magnetic field lines are schematic. Earth map from [Natural Earth](https://www.naturalearthdata.com/downloads/110m-physical-vectors/110m-land/).*

## What changes when we evaluate warnings?

**A forecast can come close to the peak too late.** During the May 2024 storm, Chronos-2 came closest to the observed peak intensity in its forecast for the day **after the peak**. Across 22 storms, its advantage over ridge regression in mean absolute peak error shrank by **87%** when only forecasts issued before onset counted.

![The reduction in mean absolute error falls from 50.60 to 6.51 nanoteslas. In 203 of 478 simulations with losses in both services, one repair helped both.](paper/illustrations/findings-bench.png)

**Which missing reports should we restore first?** The storm and flare services rely on the same outlook. In 10,000 simulated outage calendars, Bulletin and Ridge both lost warnings 478 times. Restoring one continuous gap recovered at least one warning for each service in 203 of those cases. All 203 involved November 2025.

**Choosing a model.** Set the minimum notice you need and a common false-alarm budget on validation data. Check which events each model catches, how many false alarms it actually raises, and whether the choice holds up in later years. For services that share reports, replay the same outages together.

[Reproduce the comparisons](docs/WARNINGS.md) · [Run your own joint replay](docs/JOINT.md)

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


## Quick start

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
git sparse-checkout set --no-cone '/analysis/' '/spacewx/' '/examples/' '/docs/' '/*.py' '/README.md' '/LICENSE*' '/SOURCES.md' '/experiments/' '!/experiments/support/' '/experiments/support/benchmark/' '!/experiments/generalization/' '!/experiments/updates/' '/tools/' '/kits/SpaceWx-Bench-Decisions.zip' '/kits/SpaceWx-Audit.zip' '/kits/SpaceWx-Warnings.zip' '/kits/SpaceWx-Bench-Frozen.zip' '/paper/illustrations/overview-bench.png' '/paper/illustrations/findings-bench.png'
git checkout
python -m pip install numpy==2.2.6
```

This covers the D7 example, both warning services, joint replay and the three standard reproduction studies. To fetch the remaining files for other studies, run `git sparse-checkout disable`.

</details>

### Load the dataset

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

### Evaluate your model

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

### Reproduce the paper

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

For the two findings above, run the extended outage study in a fresh directory.

```sh
python -m spacewx reproduce warnings --full --out extended
```

Inspect `extended/warnings/depth.csv` and `extended/warnings/restoration.csv`. The [warning guide](docs/WARNINGS.md) explains how to read both files.

Retrospective scores measure forecast skill on archived data. Replays add operational deadlines, fallbacks and shared outages. The [Frozen kit](docs/FROZEN.md) scores both versions of the archived NOAA wind replay (**Proxy**). Read `r1_no_dst/` for the warning study and the output root for the original fit with provisional Kyoto Dst. Neither feed establishes live receipt times.

## More workflows

[Standalone kits](docs/WORKFLOWS.md#standalone-kits) · [Task IDs](docs/TASKS.md) · [All guides](docs/README.md)

- <a id="load-train-validation-and-test-data"></a>[Load train, validation and test data](docs/WORKFLOWS.md#load-train-validation-and-test-data)
- <a id="run-your-first-forecast"></a>[Run your first forecast](docs/WORKFLOWS.md#run-your-first-forecast)
- <a id="diagnose-your-model"></a>[Diagnose your model](docs/WORKFLOWS.md#diagnose-your-model)
- <a id="choose-a-workflow"></a>[Choose a workflow](docs/WORKFLOWS.md#choose-a-workflow)
- <a id="why-count-storms"></a>[Why count storms?](docs/WORKFLOWS.md#why-count-storms)
- <a id="work-from-a-checkout"></a>[Work from a checkout](docs/WORKFLOWS.md#work-from-a-checkout)

| Start here | What you will find |
|---|---|
| [Walkthrough](docs/START-HERE.md) · [Quickstart](examples/quickstart) | First run, scoring and examples |
| [Adapters](examples/) · [Python API](spacewx/) | Build a model or submit predictions |
| [Hugging Face](https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench) · [Zenodo v1.4.1](https://zenodo.org/records/25744709) · [DOI 10.5281/zenodo.25744709](https://doi.org/10.5281/zenodo.25744709)
| [Paper](paper/) · [Analysis](analysis/) · [Studies](experiments/) | Results, evidence and supporting experiments |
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
