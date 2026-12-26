# SpaceWx-Bench

[Paper](paper/SpaceWx-Bench-KDD-2027-preview.pdf) · [Quickstart ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Quickstart.zip) · [Train a model](ml/README.md) · [Documentation](docs/README.md)

[Choose a download and read the arrays](docs/ML.md) · [Find a paper result](docs/REPLAY-MAP.md)

**First visit?** Extract Quickstart ZIP and open a terminal beside Quickstart.ipynb. With Python 3.11 or 3.12 and pip, run

~~~sh
python start.py
~~~

This installs NumPy locally if needed, prepares four datasets and trains a small model. Expect **4,840 verified forecasts** and **0.044863 Brier loss** for the tutorial model. The paper’s D7 ridge reference scores 0.044433. No GPU or provider download is needed. Open [the notebook](quickstart/Quickstart.ipynb) to change the model, or use the loader in the same folder.

~~~python
from spacewx_data import load_dataset
d = load_dataset("D7")
print(d.train.x.shape)  # (5816, 3)
~~~

**Data rights.** MIT covers project code only. Keep provider notices with all copies, including nested archives. GFZ Kp is CC BY 4.0. The full build fetches 17 OMNI2 files separately. Kyoto Dst excludes commercial use.

* **Belgian forecasts.** Historical Records tables B01 and B13 (also nested in Quickstart and Offline) contain parsed values from [SIDC, RWC Belgium, Royal Observatory of Belgium](https://www.sidc.be/spaceweatherservices/managed/services/applications/archive/). Under the [ROB policy](https://www.astro.oma.be/common/internet/en/data-policy-en.pdf), use these data only for private, educational or scientific purposes. Include the project name and source URL on every copy and publication. Commercial use requires prior express written consent from the Director General of ROB.
* **Solar Orbiter.** Inputs and Offline include six unchanged [NASA SPDF COHO hourly files](https://omniweb.gsfc.nasa.gov/coho/form/solo.html) (2020–2025). Credit the ESA/NASA Solar Orbiter mission, SWA/PAS and MAG teams, NASA SPDF and HelioWeb. [SPDF policy](https://spdf.gsfc.nasa.gov/data_use_policy.html) has exceptions. ESA’s SWA archive entry (10.5270/esa-ahypgn6) lists [CC BY-NC 3.0 IGO](https://creativecommons.org/licenses/by-nc/3.0/igo/). Preserve these credits and use the merged files for noncommercial research unless further rights are confirmed. We make no blanket CC0 claim.

**Need all seven tasks?** Read the [source terms](SOURCES.md), then run `python start.py --all`. To download and verify inputs without training, use `python start.py --check-inputs`. Quickstart fetches one [Inputs ZIP](docs/INPUTS.md) from GitHub (58.8 MB) and up to 17 OMNI2 files from NASA (48.2 MB). No manual file selection. Keep the observations folder private.

[Download offline D3 and R1 refits](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Offline.zip) · [All seven tasks, image downloads and data access](quickstart/README.md) · [Reproduce the paper](docs/FROZEN.md)

SpaceWx-Bench tests how well models forecast space weather and how those forecasts translate into warnings. It connects **seven forecasting tasks** to **three decision replays** using spacecraft observations, solar images and operational bulletins.

Models answer the same scheduled requests, including those with missing inputs. Each request specifies a forecast deadline, a target and which reports were available. You can trace a warning to the report that triggered it or remove the same reports from two services to see whether their ranking changes.

The SUVI track evaluates solar image contributions to radio flux and flare forecasts. LASCO C2 is a separate historical storm diagnostic. D2 and the primary R1 replay use archived Dst. The [Frozen kit](docs/FROZEN.md) also scores R1 without Dst. Observation cutoffs do not establish real-time receipt.

## Check published storm counts without installing packages

Extract SpaceWx-Bench-Start.zip from the Quickstart kits folder to a separate directory. Leave the original ZIP in place. Open a terminal in the folder containing `wxbench.py`. The same command works from a full checkout. Use Python 3.11. No extra packages, GPU or network access are needed after download.

```sh
python wxbench.py coverage
```

This checks the saved proxy replay for 104 geomagnetic storms. Both services use the same validation allowance for false alarms. History adds recent measurements to the bulletin forecast.

| Service | Timely intervals | Repeat hits | Storms warned | False alarm hours |
|---|---:|---:|---:|---:|
| Bulletin | 64 | 35 | 29 | 1,080 |
| History | 56 | 26 | 30 | 897 |

**Why count storms?** Several forecasts can warn of the same event. History hits eight fewer intervals but warns of one more storm. It catches seven storms that Bulletin misses and misses six that Bulletin catches.

## Train a model

For a full checkout, use `git clone --depth 1 https://github.com/zubin-zhou/SpaceWx-Bench.git`. Open the `SpaceWx-Bench` folder and use a fresh Python 3.11 environment. D7 training arrays are included. The ML ZIP includes its own verified Starter. Training and scoring run offline after dependency installation. The example trains a small PyTorch network on CPU and scores its forecasts and warnings.

```sh
cd ml
python -m pip install -r requirements.txt
python train.py
```

Open `resolution.html` in the printed run directory to compare your model with ridge regression. The tutorial uses retrospective OMNI measurements. The table above uses a different historical feed. Compare models on the same feed and dates.

To replace the model or prepare all seven tasks, see the training guide linked above.

## What the benchmark measures

The calendar contains 67,028 scheduled requests. The primary scores use 23,489 verified requests. Several requests can refer to the same target.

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

**Replay IDs.** R1 pairs D7 storm alerts, R2 replays D6 radio flux and R3 replays D5 flare days. The stable protocol codes are T1, T3 and T2, respectively. Use the [migration table](docs/TASKS.md#commands-and-compatibility) for older results.

Run all three example services offline with NumPy. The output includes a score table, an entry record and file lists that attain the outage bounds. Try one replay by giving a single ID.

~~~sh
python wxbench.py replay --tasks R1 R2 R3 --out ../example-services
~~~

## Where to go next

- [Data card](docs/DATA_CARD.md) and [offline inputs](docs/ACCESS.md). Run **python wxbench.py offline --cache ../observations --audit ../inputs.json** to install the packaged observations and list the remaining editions. D1 and D4–D7 need no provider downloads. The standalone offline refit ZIP also covers D3 and R1 without Dst. The standalone Starter has a separate [provider route](docs/ACCESS.md).

- [Run a predictor or score a CSV](docs/guides/model.md). For outage replay, supply predictions for each eligible report version.
- [Report a model](docs/RELEASE.md#training-and-pretraining-disclosure) or [check how corrections affect scores](docs/RELEASE.md#version-and-correction-policy).
- Run **python analysis/roster/compare.py** for Table 3 (expanded, 120 entries) and Table 23 (fixed, 87 entries). The two sets yield 580 of 1,190 and 263 of 585 distinguishable pairs, respectively.
- [Reproduce the paper’s figures and tables](paper/README.md).

Edition `2026.12.26.3`. Cite the exact Git commit and the original data providers. The MIT license covers the code. Review the [data terms](SOURCES.md) before sharing observations.

