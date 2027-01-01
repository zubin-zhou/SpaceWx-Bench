# Forecast tasks and replays in Sun-to-Earth order

From the checkout root, run **python -m spacewx physical list**. Python users import **from spacewx import physical as wx**. Use the suffix **-R** to follow a forecast task into its operational replay.

| Paper ID | Forecast | Replay | Release 1.4.1 task | Original replay |
|---|---|---|---|---|
| D1 | X-class flares | D1-R | D5 | R3 |
| D2 | Radio flux | D2-R | D6 | R2 |
| D3 | Wind field strength | — | D1 | — |
| D4 | Cross-mission wind speed | — | D3 | — |
| D5 | Dst | — | D2 | — |
| D6 | Kp updates | — | D4 | — |
| D7 | Storm risk | D7-R | D7 (KP) | R1 |

The [registry](../spacewx/tasks.json) maps the IDs. The current wheel and physical commands use paper IDs. Commands without physical retain the original IDs. **D2 means radio flux here and Dst in v1.4.1**. The NOAA R3+ radio blackout scale is a physical input. It has no connection to the numbering of replays.

## Data

From this checkout with Python 3.11 and NumPy 2.2.6:

~~~python
from spacewx import physical as wx
flare = wx.open_task("D1")
print(flare.task, len(flare.test))  # D1 4840
print(next(flare.test.index_rows())["task"])  # D1
~~~

D1, D2, D6 and D7 run from the checkout. D1 and D2 accept suvi=True with the [Images kit](../kits). For D3–D5, pass calendar= with a [prepared directory](ACCESS.md) under its original ID. Use iter_folds for multiple years or spacecraft directions. Counts include scheduled development calls, which may exceed verified paper counts.

Install the [physical wheel](../README.md#load-the-dataset) for the optional bridge. Run these examples from the checkout. D5 needs private provider data. The first D5 call can download pinned OMNI2 files.

~~~python
from spacewx import physical as wx
flux = wx.open_task("D2", wheel=True)
storm = wx.load_replay("D7-R")
print(storm["task"], storm["entry"])
print(wx.hf_config("D1"))  # D1
~~~

For D3, D4 and D5, use wx.iter_folds("D5", wheel=True) with the corresponding task ID. D5 is rebuilt locally from verified OMNI records. Set SPACEWX_OFFLINE=1 to require cached records.

For the old wheel only, explicitly pass wheel="legacy" to open_task or load_replay. Legacy replay records are under raw. Use wx.hf_config("D1", legacy=True) with the [pinned dataset](https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench/tree/724eaa15b7a869fe0ea97fde2396e570e3cd1ac8). Year and direction suffixes stay intact, e.g. D3-2025 maps to D1-2025. D5 has no hosted configuration.

## Models

Copy [examples/physical.py](../examples/physical.py) and edit candidates(task). It receives the paper ID and returns named training functions. Each function fits one training partition and returns a predictor for unseen inputs. Use fresh paths and trusted code.

~~~sh
python -m spacewx physical evaluate D1 --model examples/physical.py --out flare
python -m spacewx physical evaluate D1 --submission flare/predictions --out checked
~~~

The equivalent Python call is wx.evaluate("D1", "flare", model="examples/physical.py"). Add --suvi for image-aware models on D1 or D2. D3–D5 require --calendar and [scalar dependencies](requirements/scalar.txt) for scoring. Read physical.csv for bulletin tasks and scores/ for scalar metrics. Use --legacy-submission only to import a complete, sealed legacy predictions directory for the matching task.

## Replays

Edit fit(service, train, validation) in the same example. It receives D1-R, D2-R or D7-R and returns a predictor for one eligible input option. Return a probability for flare days or storms and a flux value in sfu for D2-R. Each missing report can change which option is eligible.

~~~sh
python -m spacewx physical replay both --model examples/physical.py --out warnings
python -m spacewx physical joint --storm warnings --flare warnings --out joint
python -m spacewx physical replay D2-R --model examples/physical.py --out radio
~~~

Use wx.replay("both", "warnings") and wx.joint("joint", storm="warnings", flare="warnings") in Python. Both selects the storm and flare services. Their false alarms are measured in hours and quiet days respectively. For radio flux, physical.csv gives a negative-MAE margin relative to trend, so positive favors the entry. Inspect joint.csv for outcomes under the same missing files. The default scenario removes three November 2025 bulletins. For another window supply --year and --missing with distinct UTC stamps.

## Records and reproduction

Each physical run adds physical.json with the source IDs and registry fingerprint. Where available, physical.csv pairs task with source_id. Legacy logs, filenames, adapter input records, selection.json, raw folds and sealed CSVs retain original IDs. The model hash in physical.json identifies your adapter. A replay runner may separately record the generated bridge script. Reuse the same release and inputs when comparing scores. Two historical KP packages have different 2026 upstream risk inputs. Use the recorded KP archive hash to distinguish the checkout from older Compare inputs.

Run [paper reproduction](../README.md#reproduce-the-paper) with the unchanged reproduce command. The archived [protocol names](TASKS.md) and paths remain valid. Historical scripts still use [examples/example.py](../examples/example.py).

## Lightweight legacy checkout

These commands fetch the public legacy version only. Use its original commands for archived work.

```sh
git clone --depth 1 --filter=blob:none --no-checkout https://github.com/zubin-zhou/SpaceWx-Bench.git SpaceWx-lite
cd SpaceWx-lite
git sparse-checkout set --no-cone '/analysis/' '/spacewx/' '/examples/' '/docs/' '/*.py' '/README.md' '/LICENSE*' '/SOURCES.md' '/experiments/' '!/experiments/support/' '/experiments/support/benchmark/' '!/experiments/generalization/' '!/experiments/updates/' '/tools/' '/kits/SpaceWx-Bench-Decisions.zip' '/kits/SpaceWx-Audit.zip' '/kits/SpaceWx-Warnings.zip' '/kits/SpaceWx-Bench-Frozen.zip' '/paper/illustrations/overview-bench.png' '/paper/illustrations/findings-bench.png'
git checkout
python -m pip install numpy==2.2.6
```

This legacy checkout covers the original D7 example, both warning services, joint replay and the three standard reproduction studies. To fetch the remaining files for other studies, run `git sparse-checkout disable`.
