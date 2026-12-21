# SpaceWx-Bench

Compare space weather forecasts on the same targets, then trace each warning back to the observations and bulletins available at forecast time.

[Paper (PDF)](paper/SpaceWx-Bench-KDD-2027-preview.pdf) · [Offline starter](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip) · [Try a model](START-HERE.md) · [Data access](docs/ACCESS.md) · [Reference scores](docs/LEADERBOARD.md)

## Datasets and tasks

The seven tasks cover **67,028 scheduled forecasts** and **23,489 verified primary forecasts**. The table reports the primary evaluation for each task. R1–R3 replay decisions on three of these datasets. They reuse the same records.

| Task | Data sources | Prediction target | Primary evaluation | Verified targets |
| --- | --- | --- | --- | ---: |
| [D1 · Magnetic field](experiments/support/examples/notebooks/D1.ipynb) | Wind MFI and plasma measurements | Solar wind magnetic field magnitude | 72 h · RMSE | 671 |
| [D2 · Geomagnetic activity](experiments/support/examples/notebooks/D2.ipynb) | OMNI2 and Kyoto Dst | Dst index | 24 h · RMSE | 8,760 |
| [D3 · Spacecraft transfer](experiments/support/examples/notebooks/D3.ipynb) | Parker Solar Probe and Solar Orbiter, JPL trajectories | Radial solar wind speed across missions | 24 h · orbit-weighted RMSE | 768 |
| [D4 · Geomagnetic outlook](experiments/support/examples/notebooks/D4.ipynb) | NOAA SWPC bulletins and Kp records | Kp ≥ 5 in a three-hour interval | Third update · Brier score | 4,840 |
| [D5 · Solar flares](experiments/support/examples/notebooks/D5.ipynb) | NOAA SWPC outlooks and flare catalogs | X1 or stronger flare on a UTC day | Third update · Brier score | 598 |
| [D6 · Solar radio flux](experiments/support/examples/notebooks/D6.ipynb) | NOAA SWPC radio flux reports | Daily F10.7 flux | 21, 45 and 69 h · MAE | 3,012 |
| [D7 · Combined forecast](docs/REPLAY.md) | Kp outlooks, solar wind and geomagnetic history | Probability of Kp ≥ 5 | 24 h · Brier score | 4,840 |

**Which data do I need?** The starter includes derived records for D4–D7 and offline practice examples. Formal D1–D3 scores require [matching local files](docs/DATASETS.md#verify-local-editions). Refitting the real-time proxy in the paper requires [154 registered files](analysis/warnings/README.md). See [provider terms](SOURCES.md) before redistributing data.

| Decision replay | Uses | What is counted? |
| --- | --- | --- |
| [R1 · Storm warnings](analysis/decisions/README.md) | D7 at 24 and 48 h | Timely warnings for 104 distinct storms and false alert hours |
| [R2 · Flare warnings](docs/TASKS.md) | D5 across three updates | 598 verified days, including 22 X1+ days |
| [R3 · Radio flux](docs/TASKS.md) | D6 at three leads | Forecast error over 981 complete issues |

[External checks](docs/TASKS.md) use New York electricity load (E1) and eastern Pacific cyclone intensity (E2). They are separate from the seven space weather tasks.

## Reproduce the main result

Download and extract the [starter](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Start.zip) or clone this repository. From its root, run the following with Python 3.11. This step uses only the standard library.

```sh
python wxbench.py coverage
```

Both services flagged **63 storm intervals** in time. The bulletin model repeated 34 hits within storms it had already covered. Adding measurement history reduced repeats to 25. That left **29 versus 38 distinct storms** with a timely warning. [Inspect the 12 gains and 3 losses](analysis/decisions/storms.csv) or [compare false alert costs](analysis/tradeoffs/README.md).

## Try a model

Use a fresh output directory for each run. The example uses retrospective OMNI data, so its scores differ from the proxy comparison above.

```sh
python -m pip install numpy==2.2.6
python wxbench.py trial --omni --out ../demo
```

[Submit predictions or a Python model](START-HERE.md) · [Fit the proxy model](analysis/warnings/README.md) · [Run the seven tasks](analysis/primary/DESIGN.md)

## Repository guide

| I want to… | Start here |
| --- | --- |
| Choose inputs and check time splits | [Data card](docs/DATA_CARD.md) · [Task registry](docs/TASKS.md) · [Access and checksums](docs/ACCESS.md) |
| Train or score a model | [Examples](examples/) · [Python API](spacewx/README.md) · [Evaluation](docs/EVALUATION.md) |
| Reproduce a table or figure | [Paper guide](paper/README.md) · [Analysis](analysis/README.md) · [Technical reference](docs/technical/README.md) |
| Explore baselines and robustness | [Experiment guide](docs/EXPERIMENTS.md) · [Reproduction instructions](docs/REPRODUCE.md) |
| Cite or contribute | [Citation](CITATION.cff) · [Code license](LICENSE) · [Contributing](.github/CONTRIBUTING.md) |
