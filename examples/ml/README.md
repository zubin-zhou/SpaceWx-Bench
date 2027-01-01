# Train your first space weather model

**Frozen evaluation** · The D7 arrays, edition features and embedded scorer share the same pre-test risk fit. The OMNI example uses a different input feed from the Proxy comparison.

Predict whether Kp reaches 5 in a target interval. Then see which storms your probabilities catch under shared bulletin loss. This is a CPU tutorial for D7 and R1, with retrospective OMNI inputs. The small network illustrates the interface. It is not a recommended baseline.

1. [Download the ML kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-ML.zip), extract it into a writable folder and open a terminal there. From a checkout, work in ml instead. See [source terms](RIGHTS.md).
2. In a fresh Python 3.11 environment run `python -m pip install -r requirements.txt`. If your environment already has NumPy and PyTorch, try it directly.
3. Run **python train.py**. The ML ZIP includes its pinned scoring archive and verifies its SHA-256 locally. No first-run download, provider account or GPU is required after setup. In a checkout, keep the kits directory beside ml.

Open **forecast/primary.csv** in the printed run folder for 24 h Brier loss (lower is better). **summary.json** connects the forecast and warning populations. **warning/endpoints.csv** contains the stress results. Storm hits and false warning hours must be read together. The warning scorer has its own matched targets and fallback rules.

## Can the test calendar separate your models?

Every training run writes **resolution.html** and **resolution.json** in the printed folder. Open the HTML locally to compare your model with ridge on the official forecast score. Positive gains favor your model. The interval describes uncertainty in the observed difference. If it includes zero the ordering is unresolved. The detectable gain estimates how large a shift this comparison can detect at 80% power. It is specific to the pair. D3 uses whole orbits within each transfer direction. Other tasks show 28-day blocks first and repeat with 14 and 56 days.

To compare two D7 runs directly, replace the sample paths below. You can also use CSV submissions with the same header and keys. The script reads predictions only. It pairs them by call ID, then uses the pinned scorer for 20,000 draws. A comparison takes NumPy and the same data dependencies as scoring that task. No PyTorch is needed to compare saved predictions.

~~~sh
python compare.py --task D7 --entry new/calls.csv --reference old/calls.csv --out comparison
~~~

Omit --reference for ridge. For D1 through D6 use paths such as new/run/D2/calls.csv and set --task accordingly. For D1 through D3 add --calendars full/scalar/calendars. Choose a fresh --out. Keep training rules and inputs comparable. This is a pointwise comparison conditional on the fitted models. Trying many models requires separate selection and multiplicity controls. Use the warning outputs to check event coverage.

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

## Prepare all seven tasks

Use this path for local arrays and the separate proxy trial. To try a network on D7 you can skip it. Read [RIGHTS.md](RIGHTS.md) before fetching. Files stay on your machine and each provider's terms still apply. Do not redistribute the cache or assume the code license covers derived arrays.

In the extracted folder with Python 3.11, run

```sh
python -m pip install -r requirements-scalar.txt
python prepare.py --all --fetch --out full
```

On an empty cache, preparing all tasks and the optional historical proxy requires 115 distinct provider files. To start offline, run **python prepare.py --tasks D4 D5 D6 D7 --out local**. For a verified private cache omit **--fetch**. The script checks the starter and provider versions before building. It reuses shared files, builds scalar calendars and reference scores, writes split NPZ files to **full/arrays** and runs the proxy in **full/trial**. Check **full/scalar-inputs.json** and **full/proxy.json** for input details.

To train on D2, install requirements.txt as above, then run

```sh
python train.py --task D2 --calendars full/scalar/calendars
```

Each fold gets its own fit. Substitute D1 or D3 as needed. For D4 through D7 use e.g. `python train.py --task D4`. D4 and D5 use probabilities. D6 uses regression.

### Smaller runs and recovery

* With just NumPy and the starter, `python prepare.py` exports D4 through D7 to data/arrays. The first starter download is independent of --fetch.
* For D2 alone run `python prepare.py --tasks D2 --fetch --out local` and use local/scalar/calendars. To skip the proxy use `--tasks D1 D2 D3 D4 D5 D6 D7` in place of --all.
* To check inputs without rebuilding run `python prepare.py --all --check-only`. Add --fetch to retrieve missing files. Reports go to a new audit folder in observations. Set --cache PATH consistently to use another location.
* Interrupted during download? Rerun the same command. Completed files are checked again. If building already started, choose a fresh --out. With complete inputs and the starter on disk, omit --fetch for offline use.
* A different edition fails verification. Keep your copy, inspect the report and use a separate cache for the required edition. If the provider no longer offers it, run the unaffected tasks.

## Packaging

* To rebuild this ZIP from a checkout use `python -B pack.py` in ml with NumPy installed and a new ZIP destination name available. SHA256SUMS covers the extracted files. The original [benchmark guide](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/START-HERE.md) covers CSV submissions and the full protocol.
