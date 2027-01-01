<h1 align="center">SpaceWx-Bench</h1>

<p align="center"><strong>Multimodal space weather forecasting and warnings under operational constraints</strong></p>

<p align="center">7 forecast tasks &nbsp;·&nbsp; 3 service replays &nbsp;·&nbsp; 120 model entries &nbsp;·&nbsp; 104 storms</p>

[Hugging Face](https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench-Physical) · [Zenodo 2.0.0](https://doi.org/10.5281/zenodo.25865498) · [Historical release 1.4.1](#standalone-release)

[Earlier paper preview](paper/SpaceWx-Bench-KDD-2027-preview.pdf) · [Legacy quickstart ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Quickstart.zip) · [Train a model](docs/PHYSICAL.md) · [Documentation](docs/README.md)

## Do more accurate forecasts give people more time to prepare?

SpaceWx-Bench combines solar images, spacecraft and ground measurements, and operational bulletins across **seven forecasting tasks**. Three historical replays trace forecasts to the first warning for each storm or flare day and test how missing reports affect radio flux forecasts.

[Load data](#load-the-dataset) · [Evaluate a model](#evaluate-your-model) · [Reproduce results](#reproduce-the-paper)

![Seven tasks span the Sun, solar wind and Earth. Storm and flare services share a NOAA outlook. The radio replay uses separate reports.](paper/illustrations/overview-bench.png)

*The suffix -R links a replay to its forecast task. The solar image (NOAA GOES-18 SUVI, 1 Feb 2025) and magnetic field trace (NASA Wind, 24 hourly samples before 2 Jan 2025) illustrate separate inputs. Flow and magnetic field lines are schematic. Earth map from [Natural Earth](https://www.naturalearthdata.com/downloads/110m-physical-vectors/110m-land/).*

## What changes when we evaluate warnings?

**A forecast can come close to the peak too late.** During the May 2024 storm, Chronos-2 came closest to the observed peak intensity in its forecast for the day **after the peak**. Across 22 storms, its advantage over ridge regression in mean absolute peak error shrank by **87%** when only forecasts issued before onset counted.

![The reduction in mean absolute error falls from 50.60 to 6.51 nanoteslas. In 203 of 478 simulations with losses in both services, one repair helped both.](paper/illustrations/findings-bench.png)

**Which missing reports should we restore first?** The storm and flare services rely on the same outlook. In 10,000 simulated outage calendars, Bulletin and Ridge both lost warnings 478 times. Restoring one continuous gap recovered at least one warning for each service in 203 of those cases. All 203 involved November 2025.

**Choosing a model.** Set the minimum notice you need and a common false-alarm budget on validation data. Check which events each model catches, how many false alarms it actually raises, and whether the choice holds up in later years. For services that share reports, replay the same outages together.

[Reproduce the comparisons](docs/WARNINGS.md) · [Run your own joint replay](docs/PHYSICAL.md#replays)

## What the benchmark measures

This page uses **Sun-to-Earth IDs**. The [ID guide](docs/PHYSICAL.md) maps them to the original release and archived studies.

Seven forecasting tasks cover **67,028 scheduled requests**. Primary scores use **23,489 verified requests**. Three replays turn forecasts into decisions under fixed deadlines and missing reports.

| Task | Forecast target | Inputs | Primary score | Verified calls |
|---|---|---|---|---:|
| D1 | X1 or stronger flare on a UTC day | NOAA outlooks and flare catalogs | Third update · Brier | 598 |
| D2 | Daily F10.7 radio flux | NOAA radio flux reports | 21, 45 and 69 h · MAE | 3,012 |
| D3 | Solar wind magnetic field strength | Wind field and plasma observations | 72 h · RMSE | 671 |
| D4 | Radial solar wind speed across missions | Parker Solar Probe, Solar Orbiter and JPL trajectories | 24 h · orbit-weighted RMSE | 768 |
| D5 | Geomagnetic Dst index | OMNI2 and Kyoto Dst | 24 h · RMSE | 8,760 |
| D6 | Kp ≥ 5 in a three-hour interval | NOAA outlooks and Kp records | Third update · Brier | 4,840 |
| D7 | Probability of Kp ≥ 5 | Kp outlooks and measurement history | 24 h · Brier | 4,840 |

| Replay | Forecast | Question |
|---|---|---|
| D1-R | D1 | Which flare days receive a warning across successive updates? |
| D2-R | D2 | How does a missing report affect errors across forecasts that reuse it? |
| D7-R | D7 | Which storms receive a first warning, how early, and at what false alarm cost? |

The [solar and wind comparisons](docs/PHYSICS.md) test what location adds beyond scalar history. On 981 radio forecast issues, an HMI magnetic position correction lowers mean absolute error by **5.8%** with missing inputs included. A separate 2023 interval spans zero. SUVI supports scoring and refitting. LASCO C2 supplies a separate historical storm diagnostic.


## Quick start

**Data only?** Start with the [physical-ID loaders](#load-the-dataset). For just the four offline comparisons, download [Audit (0.6 MB)](docs/AUDIT.md).

**Paper IDs.** Run the examples from this checkout with Python 3.11. The data wheel is optional for CLI evaluation. For older experiments, see the [lightweight legacy checkout](docs/PHYSICAL.md#lightweight-legacy-checkout).

~~~sh
python -m pip install numpy==2.2.6
~~~

### Load the dataset

Use the **2.0.0 release** for paper IDs. Download the [wheel](https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench-Physical/resolve/main/spacewx_bench_physical-2.0.0-py3-none-any.whl) and install it from the download directory. The two data platforms carry identical wheels.

~~~sh
python -m pip install ./spacewx_bench_physical-2.0.0-py3-none-any.whl
~~~

~~~python
import spacewx_physical as wx
flux = wx.load_dataset("D2")
schedule = wx.load_replay("D2-R")
print(flux.task, schedule["entry"]["forecast"])  # D2 D2
~~~

Alternatively, install datasets and load the hosted dataset with the same IDs.

~~~python
from datasets import load_dataset
flux = load_dataset("Zubin-Zhou/SpaceWx-Bench-Physical", "D2")
schedule = load_dataset("Zubin-Zhou/SpaceWx-Bench-Physical", "D2-R")
~~~

See [folds and local D5 preparation](docs/PHYSICAL.md#data). From this checkout, [open a forecast split](docs/PHYSICAL.md) with NumPy alone.

```python
from spacewx import physical as wx
d = wx.open_task("D7")
print(len(d.train), len(d.val), len(d.test))  # 5816 5312 9664
```

<a id="standalone-release"></a>
<details>
<summary>Standalone release · Hugging Face and Zenodo v1.4.1 (legacy IDs)</summary>


**Original IDs only in this subsection.** Both standalone examples load flares (release D5, paper D1). For a single ID system across all loaders, use the [checkout bridge](docs/PHYSICAL.md#data).

**Hugging Face Datasets.** Install `datasets` in your data environment, then select a configuration from the [dataset card](https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench).

```python
from datasets import load_dataset
data = load_dataset("Zubin-Zhou/SpaceWx-Bench", "D5", revision="724eaa15b7a869fe0ea97fde2396e570e3cd1ac8")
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

</details>

### Evaluate your model

Use **physical** for paper IDs. Commands without it keep their original meanings.

Run from the repository root. Use a fresh output path each time.

```sh
python -m spacewx physical list
python -m spacewx physical evaluate D7 --model examples/physical.py --out run
python -m spacewx physical evaluate D7 --submission run/predictions --out check
```

For D7, read `run/physical.csv` for held-out scores and `run/selection.json` for validation results. Replace the [example](examples/physical.py) with your own Python file or [submit predictions](docs/PHYSICAL.md#models). D1, D2, D6 and D7 work offline. D3–D5 use local calendars. The GitHub CLI uses `spacewx`. The current data loader uses `spacewx_physical`. Archived scores, filenames and progress messages use legacy IDs. Check `physical.json` for the mapping.

**[Evaluate storm and flare warnings](docs/PHYSICAL.md#replays)** and **[replay a shared outage](docs/PHYSICAL.md#replays)** with the same predictions.

```sh
python -m spacewx physical replay both --model examples/physical.py --out demo_warnings
python -m spacewx physical joint --storm demo_warnings --flare demo_warnings --out shared
```

For your own model, copy the example to a trusted file and pass its path to `--model`. Forecast scoring calls `candidates(task)`. Warning evaluation calls `fit(service, train, validation)` for each service. A D7 prediction file alone cannot score the replacement bulletins needed during outages.

Open `demo_warnings/physical.csv` for hits, gains, losses and false alarms. Compare the intact archive, outage and single-edition repairs in `shared/joint.csv`. Check `shared/scenario.json` for the models used. Run `python -m spacewx physical replay D2-R --out radio` for radio flux errors.

### Reproduce the paper

The frozen studies keep their original IDs and filenames. From the checkout root, run the three standard CPU checks offline. Choose a new output folder.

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

The following archived guides, kits and earlier paper use [legacy IDs](docs/PHYSICAL.md).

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

**Data rights.** The [MIT License](LICENSE) covers project code only. Keep provider notices with all copies, including nested archives. GFZ Kp is CC BY 4.0. The GitHub Quickstart full build retrieves 92 SWPC and 17 OMNI2 files at source. [Storm refits](docs/OFFLINE.md) rebuild the hourly arrays locally. Keep these inputs private. Kyoto Dst excludes commercial use.

* **Belgian forecasts.** Locally restored Records tables B01 and B13 contain parsed values from [SIDC, RWC Belgium, Royal Observatory of Belgium](https://www.sidc.be/spaceweatherservices/managed/services/applications/archive/). Under the [ROB policy](https://www.astro.oma.be/common/internet/en/data-policy-en.pdf), use these data only for private, educational or scientific purposes. Include the project name and source URL on every copy and publication. Commercial use requires prior express written consent from the Director General of ROB.
* **Solar Orbiter.** Inputs and Offline include six unchanged [NASA SPDF COHO hourly files](https://omniweb.gsfc.nasa.gov/coho/form/solo.html) (2020–2025). Credit the ESA/NASA Solar Orbiter mission, SWA/PAS and MAG teams, NASA SPDF and HelioWeb. [SPDF policy](https://spdf.gsfc.nasa.gov/data_use_policy.html) has exceptions. See the [instrument credits and DOIs](SOURCES.md#spdf-data-citations) and [ESA terms](https://www.cosmos.esa.int/web/esdc/terms-and-conditions). Preserve attribution and use these files for noncommercial research.

[Full source credits](SOURCES.md) · [Code license](LICENSE) · [Report a correction](docs/RELEASE.md)
