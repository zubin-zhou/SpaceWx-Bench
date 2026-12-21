# Train your first space weather model

Predict whether Kp reaches 5 in a target interval. Then see which storms your probabilities catch under shared bulletin loss. This is a CPU tutorial for D7 and R1, with retrospective OMNI inputs. The small network illustrates the interface. It is not a recommended baseline.

1. [Download the ML kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-ML.zip), extract it into a writable folder and open a terminal there. From a checkout, work in ml instead. See [source terms](RIGHTS.md).
2. In a fresh Python 3.11 environment run `python -m pip install -r requirements.txt`. If your environment already has NumPy and PyTorch, try it directly.
3. Run `python train.py`. First use retrieves a [pinned 34 MB starter](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/a0db4c3e9f5b9711be271503390149b9873192ee/kits/SpaceWx-Bench-Start.zip) and checks SHA-256. For offline use place SpaceWx-Bench-Start.zip next to train.py before running. No provider account, GPU or raw observations needed.

Open **forecast/primary.csv** in the printed run folder for 24 h Brier loss (lower is better). **summary.json** connects the forecast and warning populations. **warning/endpoints.csv** contains the stress results. Storm hits and false warning hours must be read together. The warning scorer has its own matched targets and fallback rules.

## Replace the network

Copy [mlp.py](mlp.py) to my_model.py. Edit build_model(width), for example:

```python
def build_model(width):
    return nn.Linear(width, 1)
```

Run `python train.py --model my_model.py --out linear`. Use a new folder every time. Only load trusted Python. The adapter fits on train, standardizes observed inputs, appends missing indicators, and uses weighted loss. Return one logit per row. The adapter converts it to a probability. Use eval mode and batch-independent predictions. One fit must give the same answer on a shared input. The scorer selects on validation and handles missing bulletins. Never tune on test.

## Inspect data without the scorer

The ZIP includes these arrays. In a checkout run `python prepare.py --tasks D7` and use data/arrays instead. The official runner reads the identical split from its verified starter so edits to exported arrays cannot change official evaluation.

```python
import numpy as np
from pathlib import Path
base = Path("arrays/D7/fixed")
with np.load(base / "train.npz", allow_pickle=False) as a:
    x, mask, y, weight = (a[k] for k in ("x", "mask", "y", "weight"))
    print(a["columns"], x.shape, y.mean(), mask.mean())
```

train, val and test have 5816, 5312 and 9664 rows. True mask entries are observed. Columns are a native probability, bulletin Kp in thirds and lead hours. Keep issue, target and group for alignment. Test omits labels. Each row of versions.npz matches versions.csv by id and order. These 29868 validation/test choices are alternative inputs for replay, not independent training samples. Keep file identity to represent shared loss. Use the adapter to score them automatically.

## Other tasks

* `python prepare.py` exports D4 through D7 to data/arrays. Try `python train.py --task D4`. D4 and D5 use probabilities. D6 uses regression.
* For scalar observations install `python -m pip install -r requirements-scalar.txt`. Read RIGHTS.md first. Run `python prepare.py --tasks D2 --fetch --out local` then `python train.py --task D2 --calendars local/scalar/calendars`. Substitute D1 or D3 as needed. Each fold gets its own fit.
* `python prepare.py --all --fetch --out full` requests missing inputs, verifies versions, builds scalar calendars, exports all seven tasks and runs the separate proxy trial. Allow time for external archives. Omit --fetch for cached observations. Reuse --cache observations with a fresh --out after interruptions. Do not substitute revised files for missing versions. The first starter download is independent of --fetch.
* To rebuild this ZIP from a checkout use `python -B pack.py` in ml with NumPy installed and a new ZIP destination name available. SHA256SUMS covers the extracted files. The original [benchmark guide](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/START-HERE.md) covers CSV submissions and the full protocol.
