# D2 · Is the more accurate forecast worth more as an update?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

A group selecting a forecasting service can ask two different questions. Which forecast is most accurate after the wind update? How much worse would the group's own fallback be if that update arrived late? Both need the same target dates. The second also needs the older forecast.

[Read the results](RESULTS.md) · [Locked questions](PLAN.md) · [Raw source terms](../refresh/sources.md) · [Train and score](#fit-from-hourly-files) · [Original tree and attention models](../refresh/raw.md)

## Start with two numbers

Open [scores.csv](results/scores.csv). Choose a period, a service and member `service`. Lower W means better performance after the wind update. Subtract W from O to measure the gain against its own fallback. Compare this with using one fixed fallback for everyone. The [pair table](results/pairs.csv) does both calculations. A negative sign on one comparison and a positive sign on the other indicates a change of ordering. Look for `robust_opposite` before interpreting that change.

The [offline kit](../../../kits/studies/SpaceWx-Bench-Models.zip) contains the analytic data, sources and fixed refresh dependency. All commands start in its root or the repository root. With CPython 3.11 on Windows or Linux x86-64, use a fresh environment. For offline installation add `--no-index --find-links WHEELS` to the first command after downloading the matching wheels.

~~~sh
python -m pip install --require-hashes --no-deps --only-binary=:all: -r experiments/refresh/requirements.txt
python -IB experiments/models/replay.py
python -IB experiments/models/audit.py
~~~

These commands need no observations, model weights, accelerator or training framework. The first replay regenerates the four tables and checks their bytes. The second recomputes scores, rankings, year deletions, delay penalties and simultaneous bands by drawing blocks directly, with no imports from the first. To create a new output directory use `replay.py --out fresh`.

## Try a trained predictor

Use a separate PyTorch environment with NumPy and threadpoolctl. Download one annual weight ZIP for [1993](../../support/weights/1993.zip), [1994](../../support/weights/1994.zip), [1995](../../support/weights/1995.zip), [1996](../../support/weights/1996.zip), [2022](../../support/weights/2022.zip), [2023](../../support/weights/2023.zip), [2024](../../support/weights/2024.zip) or [2025](../../support/weights/2025.zip). Each contains just 12 numeric parameter sets. The reader checks the archive and each member against [training scales and hashes](data/weights.json) and [fit records](data/fits.json). No pickle loading.

~~~sh
python -B experiments/models/test_model.py
python -B experiments/models/checkpoint.py 2024.zip
python -B experiments/models/predict.py example wind.csv --target 2024-01-04T00:00:00Z
python -B experiments/models/predict.py predict wind.csv --target 2024-01-04T00:00:00Z --model grud --weights 2024.zip
~~~

The example has invented quiet inputs. Use `--model carry`, `tcn` or `itrans` to switch. Set `--view O`, `D`, `W`, `B` or `G` in both commands, with a new CSV for each new view. The first column is the UTC **start** of the hourly bin. Enter permitted Dst in nT, speed in km/s, density per cubic centimetre, GSM Bz and field magnitude in nT. Leave missing wind or withheld fields blank. O uses bin starts 73 through 50 hours before verification. D, W and B offer the next 24 hours of Dst, four wind channels or both. G offers wind but with the last six hours missing. The file therefore ends six rows earlier for G. The reader reconstructs the empty offered rows. Probabilities are unprojected. The nesting flag detects entry exceeding presence.

## Fit from hourly files

The historical fit used Python 3.10, PyTorch 2.4.1 with HIP, NumPy 1.26.4 and threadpoolctl 3.6.0. See the machine-readable receipts for the exact builds and the [frozen input list](../refresh/years.json). Follow [source, access and attribution rules](../refresh/sources.md). Supply permitted original annual OMNI2 files under `cache` with the exact original names and checksums for 1981–96 and 2010–25. No raw observations or reconstructible individual losses are distributed. Current files may differ from the required editions. Use the offline summaries if those editions are unavailable.

~~~sh
python -B experiments/models/train.py cache fits 1993 1994 1995 1996 2022 2023 2024 2025
python -B experiments/models/reissue.py cache fits 2024 cpu2024.json
python -B experiments/models/reduce.py cache fits fresh-data
python -IB experiments/models/replay.py --data fresh-data --out fresh-results
~~~

Training defaults to CPU. For an assigned accelerator append `--device cuda`. Use empty output paths. Train all years before reducing. To run the independent reissue on the full set, repeat the second command for each year with a fresh file. Test labels enter only at verification. The historical 48 and 24 h lead times assume hourly measurements become usable an hour after the bin closes. Each fit ends before December 5 of the preceding year and uses the original release guard. Later fits may use earlier test years. These experiments reuse historical dates, with no observed arrival claim. Training on different platforms need not produce identical parameters. For archival verification only, `reduce.py --reference DIR` checks the original sealed panel before forming the three earlier references. With this option omitted it copies their checked moments. `check_raw.py` requires the original private prediction directories and checks every block directly. The public offline path does not require them.

## What the files contain

- [Fit records](data/fits.json) include 12 training losses, schedule and forecast digests, versions and active parameter counts. [CPU checks](data/cpu.json) report maximum absolute reissue error by fit on all five views. Thresholds follow the earlier neural entrant. The CPU reader rebuilds hours independently, uses a running clock for missing data, explicit attention and dilated convolutions. [Perturbation tests](test_model.py) replace every unoffered or erased input, alter batching, compare implementations, check the paired starts and force decay off.
- [Block scores](data/scores.csv) contain counts, violations and sums of squared errors, including the three individual seeds for every new service. [Delay moments](data/delay.csv) contain midnight counts, natural gap counts, trigger counts and sums of O minus W event loss for all, old Dst flags and old Bz flags. Calendar blocks start on January 1. Keep both partial blocks. Two adjacent blocks form a 56-day group.
- [Output scores](results/scores.csv) give Dst and Kp RMSE, Brier times 1,000 for entry and presence, and violations of the event ordering. [Delay](results/delay.csv) gives cost per scheduled midnight target when flagged updates miss the deadline and the expected cost of losing the same count uniformly within each year. Missing updates affect one decision. The [bands](results/bands.csv) give point, simultaneous intervals by span and the range after each single-year deletion. Positive D−W favors W. Positive G−W means loss. Decay comparisons subtract the alternative from GRU-D. Pair signs favor the first service. The common-anchor field is checked algebraically across every draw. Point reversals by themselves do not establish stable differences.
- Per period, the planned families contain 14 event preferences, 12 GRU-D comparisons, 28 excess costs and 168 W score and gain differences. Additional descriptive families cover continuous preferences and decay contrasts, individual penalties, all five update comparisons and the B analogue. Use 10,000 paired draws within years. Compute the 95th percentile of the largest absolute deviation from the observed contrast divided by its bootstrap standard deviation. Keep annual delay fractions fixed in the uniform comparator. Recompute denominators, including RMSE. Bands are conditional on observed years and fitted models. Neither year deletion nor three fixed seeds captures all training or temporal variability.

## Methods and credit

We adapted [GRU-D](https://doi.org/10.1038/s41598-018-24271-9) to explicit channel permissions and paired it with unit decay factors. The [iTransformer](https://arxiv.org/abs/2310.06625) implementation follows the [classification encoder](https://github.com/thuml/Time-Series-Library/blob/main/models/iTransformer.py) with a four-output head and data scaled from earlier years. Its 15 tokens comprise five values and ten masks. The TCN reuses the six residual blocks from `experiments/epochs/neural.py` with left padding, a new embedding and a four-output head. All weights are fitted here from scratch. We do not reproduce a published leaderboard configuration.

Use for scientific research with [provider credits and limits](../refresh/sources.md). We thank NASA GSFC SPDF and OMNIWeb, the instrument teams, WDC for Geomagnetism, Kyoto and contributing observatories for Dst and GFZ and contributing observatories for Kp. Respect the original noncommercial restrictions and do not redistribute provider observations. [Software license](../../../LICENSE).
