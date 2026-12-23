# SpaceWx-Bench

[Read the paper](paper/SpaceWx-Bench-KDD-2027-preview.pdf) · [Download the starter](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip) · [Add a model](START-HERE.md#3-bring-a-predictor) · [Reference scores](docs/LEADERBOARD.md) · [Data access](docs/ACCESS.md)

**Prepare all external inputs.** Review [provider terms](docs/SNAPSHOT.md), then run `python snapshot.py --cache ../observations --all`. Repeat to resume. Add `--prepare ../training` after [installing dependencies](docs/SNAPSHOT.md) to build all seven tasks.

**Rebuild Wind offline.** The [frozen input guide](docs/SNAPSHOT.md) covers all 219 Wind files and eight Parker Solar Probe files. Run **python snapshot.py --cache ../observations** from this checkout.


**Train your own PyTorch model** with the [ML download](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-ML.zip) and [three-step guide](ml/README.md). Start with prepared D7 arrays, then score the same model on forecasts and warnings. For all seven tasks, follow the [local data setup](ml/README.md#prepare-all-seven-tasks).

[Compare two models](ml/README.md#can-the-test-calendar-separate-your-models) on the same calls, with paired intervals and detectable gains.

[Read the evaluation protocol](docs/PROTOCOL.md) for training cutoffs, annual inputs, service names and the frozen-classifier comparison.

Compare models and inputs on fixed dates across seven space weather tasks. Replay three decisions, trace a storm warning to its first alert and test both services under the same missing files.


**Edition 2026.12.23.1** · [Verify your copy](docs/RELEASE.md) · [Recompute the paper tables](analysis/paper/README.md) · [Expanded baselines and training coverage](analysis/roster/README.md)

**First run** · From the extracted starter or checkout, run `python wxbench.py coverage` with Python 3.11. Expect 64 versus 56 timely intervals, covering 29 versus 30 storms. [Use one model for D7 and R1](START-HERE.md#3-bring-a-predictor) or [check the 108 historical inputs](START-HERE.md#4-rebuild-from-provider-files).

**Trace one model offline** · With NumPy 2.2.6, run **python wxbench.py link --out ../trace** in a fresh location. The default D7 ridge gives 21 storms and 744 false hours on retrospective OMNI. Inspect all 9,664 decisions in calls_by_path.csv. [Recompute the tables and replay a ranking reversal](analysis/paper/README.md).

## Seven forecast tasks

The calendar contains **67,028 scheduled calls**. The primary evaluations have **23,489 verified calls**. A call is a forecast request at a specific issue time for a specific target. Several calls can share a target.

| Task | Forecast target | Inputs | Primary score | Verified calls |
|---|---|---|---|---:|
| [D1](experiments/support/examples/notebooks/D1.ipynb) | Solar wind magnetic field strength | Wind field and plasma observations | 72 h · RMSE | 671 |
| [D2](experiments/support/examples/notebooks/D2.ipynb) | Geomagnetic Dst index | OMNI2 and Kyoto Dst | 24 h · RMSE | 8,760 |
| [D3](experiments/support/examples/notebooks/D3.ipynb) | Radial solar wind speed across missions | Parker Solar Probe, Solar Orbiter and JPL trajectories | 24 h · orbit-weighted RMSE | 768 |
| [D4](experiments/support/examples/notebooks/D4.ipynb) | Kp ≥ 5 in a three-hour interval | NOAA outlooks and Kp records | Third update · Brier | 4,840 |
| [D5](experiments/support/examples/notebooks/D5.ipynb) | X1 or stronger flare on a UTC day | NOAA outlooks and flare catalogs | Third update · Brier | 598 |
| [D6](experiments/support/examples/notebooks/D6.ipynb) | Daily F10.7 radio flux | NOAA radio flux reports | 21, 45 and 69 h · MAE | 3,012 |
| [D7](docs/REPLAY.md) | Probability of Kp ≥ 5 | Kp outlooks and measurement history | 24 h · Brier | 4,840 |

Three tasks also support **decision replay**. [D7 → R1](analysis/decisions/README.md) counts first warnings for 104 storms, [D5 → R2](docs/TASKS.md) counts flare days across updates, and [D6 → R3](docs/TASKS.md) tracks flux errors when successive forecasts reuse a report.

## Reproduce the main result offline

Extract the [starter ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip) or use a checkout. Run these commands in its root with **Python 3.11**. Both use only the standard library and bundled records.

```sh
python wxbench.py doctor
python wxbench.py coverage
```

| Historical proxy · Table 5 | Timely intervals | Repeats | Storms warned | Test false hours |
|---|---:|---:|---:|---:|
| Bulletin | 64 | 35 | 29 of 104 | 1,077 |
| History | 56 | 26 | 30 of 104 | 894 |

Each storm counts once. At the same validation allowance, History reached seven storms that Bulletin missed and lost six that Bulletin caught. None of the 23 shared warnings came earlier. [Inspect the events](analysis/decisions/storms.csv) · [Trace the paper's figures and tables](paper/README.md)

## Choose a workflow

| Goal | Start here | Requirements |
|---|---|---|
| Recompute outage bounds | [Solve the two-run case](START-HERE.md#2-choose-a-question) | Bundled records and NumPy 2.2.6 |
| Evaluate a model or CSV | [Forecast adapter](examples/example.py) · [Warning adapter](analysis/warnings/example.py) · [Walkthrough](START-HERE.md#3-bring-a-predictor) | D4–D7 and the OMNI trial run offline with NumPy |
| Refit the historical proxy | [Verify provider editions](analysis/history/REBUILD.md) | 108 external inputs and [proxy dependencies](docs/requirements/proxy.txt) |
| Rebuild D1–D3 | [Start with D2](docs/ACCESS.md) | 16 provider files for D2 alone, 22 remaining across D1–D3 with the optional snapshot |

The offline OMNI trial and the historical proxy use different data feeds. Compare your model with a reference on the **same feed, dates and alert rule**. The [data card](docs/DATA_CARD.md) explains coverage and source restrictions.

## Repository map

| Directory | What you will find |
|---|---|
| [spacewx/](spacewx/README.md) · [examples/](examples/) · [tests/](tests/) | Python API, adapters and checks |
| [docs/](docs/README.md) · [kits/](kits/README.md) | Guides, input requirements and downloads |
| [paper/](paper/README.md) · [analysis/](analysis/README.md) | Current paper, evidence by figure and table, and replay scripts |
| [experiments/](experiments/README.md) | [Five research questions](experiments/README.md#find-a-study) and study scripts |

[Cite](CITATION.cff) · [Code license](LICENSE) · [Data credits and terms](SOURCES.md) · [Contribute](.github/CONTRIBUTING.md) · [Record a reproducible run](docs/RELEASE.md)

