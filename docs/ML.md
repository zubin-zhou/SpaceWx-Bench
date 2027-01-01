# Choose a download

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

Start with one ZIP. Extract to a short writable path and open a terminal in the extracted folder. Use a separate Python environment per kit. For rows marked * install `python -m pip install -r requirements.txt` first. Sizes use decimal MB. No GPU needed for these commands.

| Goal | Download (MB) | Python and data | Run | Check |
|---|---|---|---|---|
| First forecast, D4–D7 | [Quickstart](../kits/SpaceWx-Quickstart.zip) 53.81 | 3.11/3.12, pip installs NumPy locally if missing | `python start.py` | D7 tutorial 0.044863 |
| Check paper rankings and R1 | [Frozen](../kits/SpaceWx-Bench-Frozen.zip) 7.79 | 3.11*, stored forecasts | `python run.py --out results --all-pairs` | 29 vs 30 storms, control 29 vs 26 |
| Refit D3 and wind-only R1 | [Offline](../kits/SpaceWx-Offline.zip) 55.47 | 3.11*, R1 needs NASA access | `python run.py` | D3 RMSE 101.140010 km/s |
| Check SUVI and C2 | [Images](../kits/SpaceWx-Bench-Images.zip) 42.08 | Linux 3.10*, processed data | `python run.py --out results` | R3 verifies 598 days |
| [Model sets, HMI and wind ages](PHYSICS.md) | [Physics](../kits/SpaceWx-Bench-Physics.zip) 5.27 | 3.11*, grouped scores and probabilities | `python run.py --out results` | 44 of 120 retained, R2 −0.580 sfu |
| Train a neural model | [ML](../kits/SpaceWx-Bench-ML.zip) 55.63 | 3.11*, PyTorch | `python train.py` | D7 scores and R1 example |
| Audit inputs or submit | [Starter](../kits/SpaceWx-Bench-Start.zip) 54.51 | 3.11, standard library for doctor | `python wxbench.py doctor` | local installation check |
| Build all arrays and proxy | Quickstart above | 3.11/3.12, pip and provider access | `python start.py --all` | full/arrays/D1 through D7 |

Quickstart already contains Starter. For D1 only, use Starter and `python wxbench.py offline --cache ../observations`. D2 requires 16 OMNI2 files including archived Kyoto Dst. Read [provider terms](../SOURCES.md) before fetching. Quickstart `python start.py --check-inputs` verifies all inputs without fitting. Both this and --all download the [Inputs ZIP](INPUTS.md) automatically (1.53 MB) and retrieve 92 monthly SWPC files from CCMC/ISWA and at most 17 OMNI2 files (48.2 MB, 2010 through September 2026). D2 and the proxy share 15 of those files. Keep the cache private. [Recovery and version checks](ACCESS.md) · [Paper results](REPLAY-MAP.md)

The trial under full/trial is an adapter example using historical annual reissues. For the paper’s primary comparison use the Frozen kit. Its pre-test model and the D7 arrays are unchanged.

## Read one row

From the Quickstart directory after setup:

~~~python
from spacewx_data import load_dataset
d = load_dataset("D7")
print(d.metadata["policy"])
print(d.test.issue[0], d.test.target[0])
print(list(zip(d.test.columns, d.test.x[0], d.test.mask[0])))
~~~

Each row is one forecast request. issue is the UTC forecast deadline, target the verification time or interval start. Use only information eligible at issue. Archived timestamps cannot guarantee historical publication times. Different requests can share a target. Keep row order and missing rows. Fit imputers on train only. In x, mask=True marks a present value. y holds the target on train and val. Test y is None. Use val to choose settings. Multiple folds return a dictionary.

| Task | What y means | Primary evaluation | Quickstart train / test rows × features |
|---|---|---|---|
| D1 | Field strength in nanotesla | 72 h RMSE | see fold manifest after --all |
| D2 | Dst geomagnetic index in nanotesla | 24 h RMSE | see fold manifest after --all |
| D3 | Radial solar wind speed in km/s | 24 h RMSE | see fold manifest after --all |
| D4 | Three-hour storm interval (Kp ≥ 5) | third update, Brier | 23360 / 38720 × 6 |
| D5 | UTC day with an X1 or stronger flare | third update, Brier | 2832 / 4840 × 6 |
| D6 | F10.7 solar radio flux in solar flux units | 21/45/69 h MAE | 6576 / 3012 × 5 |
| D7 | Three-hour storm interval (Kp ≥ 5) | 24 h Brier | 5816 / 9664 × 3 |

For binary tasks predict a probability in [0, 1]. Brier loss averages squared probability errors. For D7, native is a risk estimate, kp_thirds represents Kp in thirds and lead is in hours. Submit all 9,664 test rows. The primary score uses 4,840 verified 24 h requests. The tutorial uses smoothing. The paper ridge reference scores 0.044433. [Schedules and warning replays](TASKS.md)
