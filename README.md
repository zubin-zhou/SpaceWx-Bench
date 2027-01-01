<h1 align="center">SpaceWx-Bench</h1>

<p align="center"><strong>Multimodal space weather forecasting and warnings under operational constraints</strong></p>

<p align="center">7 forecast tasks &nbsp;·&nbsp; 3 service replays &nbsp;·&nbsp; 120 model entries &nbsp;·&nbsp; 104 storms</p>

[Paper (PDF)](paper/SpaceWx-Bench-Final.pdf) · [Hugging Face](https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench-Physical) · [Zenodo 2.0.0](https://doi.org/10.5281/zenodo.25865498)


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


## What the benchmark measures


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

The [solar and wind comparisons](https://github.com/zubin-zhou/SpaceWx-Bench/blob/v2.0.0/docs/PHYSICS.md) test what location adds beyond scalar history. On 981 radio forecast issues, an HMI magnetic position correction lowers mean absolute error by **5.8%** with missing inputs included. A separate 2023 interval spans zero. SUVI supports scoring and refitting. LASCO C2 supplies a separate historical storm diagnostic.


## Quick start

Use Git and Python 3.11. If you already have the checkout, start at the pip command in the repository root. Use a fresh output folder for each run.

~~~sh
git clone --depth 1 https://github.com/zubin-zhou/SpaceWx-Bench.git
cd SpaceWx-Bench
python -m pip install numpy==2.2.6
python -m spacewx list
~~~

The example forecast, warning, joint and paper checks below need only NumPy.

### Load the dataset

~~~python
import spacewx as wx
flare = wx.load_dataset("D1")
print(flare.task, len(flare.test))  # D1 4840
~~~

For images, replay schedules and multiple folds, install the [data wheel](https://doi.org/10.5281/zenodo.25865498).

~~~sh
python -m pip install https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench-Physical/resolve/main/spacewx_bench_physical-2.0.0-py3-none-any.whl
~~~

 Use wx.iter_folds("D3") or wx.load_replay("D1-R"). D5 downloads 2010–2025 OMNI records from NASA on first use, checks their hashes and builds three folds locally. Set SPACEWX_OFFLINE=1 to require cached records. See [provider terms](SOURCES.md).

For the hosted example, first run python -m pip install datasets. This example requires a network connection.

~~~python
from datasets import load_dataset
flux = load_dataset("Zubin-Zhou/SpaceWx-Bench-Physical", "D2")
~~~

### Evaluate your model

Edit [the example](examples/physical.py) to implement candidates(task) and fit(service, train, validation).

~~~sh
python -m spacewx evaluate D1 --model examples/physical.py --out flare
python -m spacewx evaluate D1 --submission flare/predictions --out checked
python -m spacewx replay both --model examples/physical.py --out warnings
python -m spacewx joint --storm warnings --flare warnings --out shared
python -m spacewx replay D2-R --out radio
~~~

Compare flare/physical.csv and checked/physical.csv. Read warnings/warnings.csv for D7-R and D1-R, shared/joint.csv for recoveries and radio/scores.csv for flux. For D3–D5 use python -m spacewx prepare D3 --source PATH --out local/D3 with the corresponding ID. For scoring supply --calendar with a prepared calendar and install [scalar dependencies](docs/requirements-scalar.txt).

### Reproduce the paper

~~~sh
python -m spacewx reproduce all --out results
python -m spacewx reproduce warnings --full --out extended
python tests/verify_results.py results extended
~~~

The last command checks 49 result files byte for byte on the reference environment. If another numerical library produces different bytes, compare the reported file before interpreting the difference.

Download [all paper results](analysis/SpaceWx-Paper-Results.zip) or start with [forecast rankings](analysis/roster/scores.csv), results/audit/table8.csv for replay comparisons and results/frozen/D7-R_no_dst/policy.csv for storm warnings. Use results/warnings/table9.csv and table10a.csv for model choice and shared outages. See [the guide](docs/PHYSICAL.md).

### Historical studies

See the [historical study guide](docs/HISTORY.md) for the original tools and task ID mapping. Use the commands above to work with the paper IDs. Code uses the [MIT license](LICENSE). Data retain their [source terms](SOURCES.md).
