# Your first space weather forecast

[SPDF data citations and instrument credits](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/SOURCES.md#spdf-data-citations)

Use Python 3.11 or 3.12 with pip. Extract the [Quickstart ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Quickstart.zip) to a writable folder. Open a terminal next to this guide. In a repository checkout, first enter the quickstart folder.

~~~sh
python start.py
~~~

This checks NumPy, installs version 2.2.6 into a private .packages folder if needed, prepares four datasets, trains a small probability model and runs the official scorer. No GPU, account or observation download is needed. With the pinned NumPy installed, it runs offline. Keep the embedded Starter ZIP intact.

Look for **4,840 forecasts and Brier loss 0.044863**. The Brier loss is mean squared error for probabilities. Lower is better. This tutorial uses the supplied smoothed forecast example. The paper's D7 ridge reference scores 0.044433.

Open **Quickstart.ipynb** in Jupyter to change the model. Or load the arrays in Python from this folder.

~~~python
from spacewx_data import load_dataset
data = load_dataset("D7")
print(data.train.x.shape, data.train.y.mean())
print(data.train.columns)
~~~

Each split has x, mask, columns, issue and target. Use train for fitting and val for model selection. Test features are in scoring order. Test labels are withheld. Do not shuffle the predictions. Multiple folds return a dictionary keyed by fold name. Pass fold= with a key to select one. Inspect metadata for timing rules. The loader verifies array digests and accepts D1 through D7.

| Goal | Command | Contents |
|---|---|---|
| Data only | `python start.py --data-only` | D4 storm outlook updates, D5 flare days, D6 radio flux and D7 storm risk |
| Download refit code | `python start.py --offline` | Extract for standalone D3 and wind-only R1. R1 retrieves its inputs from NASA. |
| Verify all inputs without training | `python start.py --check-inputs` | Download, check and cache the seven tasks and proxy inputs. No ML libraries needed. |
| Add external measurements | `python start.py --all` | D1 magnetic field, D2 storm index, D3 solar wind transfer, D4–D7 and the proxy warning example |
| Recompute rankings and both R1 replays | `python start.py --frozen` | Downloads the independent Frozen ZIP. Extract it and follow its README. |
| Evaluate images | `python start.py --images` | Downloads the Linux SUVI and historical C2 ZIP. Extract it and follow its README. |

[Task and array guide](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/docs/ML.md) · [Paper results](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/docs/REPLAY-MAP.md)

Before --check-inputs or --all read the [source terms](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/SOURCES.md). Both commands automatically download [SpaceWx-Inputs.zip](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Inputs.zip) (1.53 MB, six Solar Orbiter files), then retrieve 92 monthly NOAA/SWPC files from NASA CCMC/ISWA and up to 17 version-matched NASA OMNI2 files (48.2 MB). These include Kyoto Dst for scientific use only. The full build installs extra dependencies locally. No registration or manual file selection is needed for these downloads.

If GitHub is unavailable, copy the verified ZIP beside start.py or one folder above it. Either folder's kits subdirectory also works. To use the original provider route instead, add `--providers` (up to 115 files, or 109 if you have SpaceWx-Offline.zip). A conflicting file stops import. Keep observations and full private. Repeat the command after interruptions. Verified files are reused. An interrupted provider file may restart. The optional ZIP downloads resume within a file if the host supports ranges. A changed provider file fails verification. Keep it separate and use the [recovery guide](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/docs/ACCESS.md). The four local tasks remain usable.

The default output is data/arrays. The full build uses full/arrays and takes precedence once complete. To use the original CLI, extract the Starter ZIP separately and follow START-HERE.md. [Paper and credits](https://github.com/zubin-zhou/SpaceWx-Bench)
