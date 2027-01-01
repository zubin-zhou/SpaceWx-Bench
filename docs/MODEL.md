# Forecast models and CSV scoring

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

Run commands from the repository root. Use a fresh output directory for each run.

Choose the interface that matches your question. Start with the [data card](DATA_CARD.md) for task coverage and input restrictions.

| Goal | Input | What to check |
|---|---|---|
| Score a forecast on the original calendar | [Validation and test CSVs](EVALUATION.md#enter-your-own-forecasts) | Keep the supplied keys. Use validation to choose thresholds. |
| Trace a D7 model into R1 warnings | [Python adapter](../analysis/warnings/example.py) | Compare the same fit across leads and fallbacks in summary.json. |
| Replay shared outages | Adapter or its options.csv | Supply one probability per eligible option. A final forecast alone cannot recover fallback predictions. |

## Trace one fit through D7 and R1

Use **retrospective OMNI** for this offline example. For the historical proxy comparison of 29 versus 30 storms run `python wxbench.py coverage`. Run in the directory containing wxbench.py.

~~~sh
python -m pip install numpy==2.2.6
python wxbench.py link --out ../trace
~~~

Open **../trace/summary.json**. The first two rows below isolate the change of targets. The third adds the second lead. The fourth applies the shared fallback.

| Results in summary.json | Calls | Default ridge Brier |
|---|---:|---:|
| d7_primary_24h | 4,840 | 0.044433 |
| d7_paired_24h | 4,824 | 0.044378 |
| d7_paired_both | 9,648 | 0.044695 |
| r1_paired_both | 9,648 | 0.044683 |

Inspect **calls_by_path.csv**. Sixteen 24-hour targets lack a paired lead. Of the remaining calls, 9,018 must agree across the two scorers. The other 630 use the R1 fallback at 48 hours. The default is **Probability on OMNI** in Table 6, with 21 storms and 756 false hours. See **warning/events.csv** for notices and **warning/endpoints.csv** for exact outages. The adapter must give the same probability for an input whether scored alone or with other bulletin editions. The separate CSV test below checks row order.

## Try your own model

First run the bundled adapter. Expect 22 storms and 834 false hours. Then copy [example.py](../analysis/warnings/example.py) outside this directory, edit its fitting or prediction function and supply your copy with **--model** and a fresh **--out** path. Only load code you trust.

~~~sh
python wxbench.py link --model analysis/warnings/example.py --out ../example-trace
~~~

For D7, candidates(task) returns a mapping from model names to fit functions. Each fit(train) returns a predict(batch) function. Return one probability per input row, in order. Prediction batches have no labels. Keep the input clock, validation rule and fallback fixed when changing only the model.

Save the commit, task, fold, model revision, seed, inputs, validation choices and [training disclosure](RELEASE.md#training-and-pretraining-disclosure) with your results. Mark unknown pretraining dates explicitly. For a [model proposal](../.github/CONTRIBUTING.md), share runnable code and aggregate checks. Keep row-level output local.

## Inspect the training data

**Inspect a fold first.** From the package root, run this in Python with NumPy installed. D4–D7 use bundled inputs. For D1–D3, pass a second argument such as `wxbench.splits("D2", "../scalar/calendars")` after [rebuilding the calendars](ACCESS.md). Iterate over all folds for a reported score.

~~~python
import wxbench
fold = next(wxbench.splits("D7"))
print(fold.train.columns, fold.train.x.shape, fold.val.x.shape, fold.test.x.shape)
assert fold.test.y is None and fold.test.weight is None
~~~

Expect 5,816 training, 5,312 validation and 9,664 test rows with three columns each. Use `fold.train.x`, `.y` and `.weight` with NumPy or scikit-learn. Fit any imputer and scaler on training rows alone. `.mask` marks finite entries.

**PyTorch is optional.** After installing a compatible PyTorch build, continue in the same session.

~~~python
train = fold.train.loader(batch_size=64, shuffle=True, seed=17)
test = fold.test.loader(batch_size=256)
batch = next(iter(train))
assert set(batch) == {"x", "mask", "index", "y", "weight"}
assert sum(len(b["index"]) for b in test) == 9664
~~~

The loader zero-fills missing features and returns the mask separately. Keep the index to preserve row order. For external tools, use `wxbench.py export` to get keyed CSV or NPZ files. Use `wxbench.splits` for the screened training rows used by the primary scorer.

## Check separate scoring and CSV round trips

These optional commands run the forecast and warning evaluations separately with the same [example](../analysis/warnings/example.py). Use **link** above when you want both scores from one fit.

~~~sh
python wxbench.py run --tasks D7 --model analysis/warnings/example.py --out ../forecast
python wxbench.py trial --omni --model analysis/warnings/example.py --out ../warning
~~~

| Check | Where to look | What is being compared |
|---|---|---|
| D7 forecast | `../forecast/run/primary.csv` | Brier loss on 4,840 targets at 24 h. Submit all 9,664 calls. |
| R1 warning | `../warning/model/scores.csv` | 4,824 targets with both leads. Check storms covered and false hours together. The example reaches 22 storms at 834 false hours. |
| R1 replay | `../warning/verified.json` and `../warning/model/changes.csv` | The same predictions must give the same result after reversing CSV order. Inspect the individual storms gained and lost. |

**Python interface.** `candidates(task)` returns a dictionary from candidate names to fitting functions. Each `fit(train)` returns `predict(batch)`. Learn from `train.x` and `train.y`. Read `batch.x` in row order. Labels are hidden at prediction time. For this three-column example the inputs are a measurement probability, Kp in thirds (15 means Kp 5) and lead in hours. Check `batch.columns` before changing features. Return a one-dimensional array with one finite value per row. D4, D5 and D7 require probabilities in [0,1]. D6 requires nonnegative flux. Keep preprocessing inside each fit. The runner uses validation data to choose among candidates.

**CSV interface.** Use the forecast keys for D7. A separate R1 template lists the alternatives for every eligible bulletin. Generate it with `python wxbench.py matched --omni --template --out ../options`. Fill **id,p** using the provided IDs. Never transfer option IDs across feeds.

**For a forecast score**, start from [the forecast adapter](../examples/example.py). Return one prediction per call. Alternatively use the template and keep every **call_id**, including repeated target times.

~~~sh
python wxbench.py export --tasks D7 --format csv --out ../features
python wxbench.py run --tasks D7 --model examples/example.py --out ../custom
python wxbench.py score D7 --csv ../custom/run/D7/calls.csv --out ../rescored
~~~

The first command exports features and keys. Keep the header **call_id,panel,issue_utc,target_utc,prediction**, preserve all keys and fill only the prediction column. Match by **call_id** even if row order changes. Use only training and validation records when fitting or choosing settings. See [forecast scoring](EVALUATION.md) for fold and range checks.

**For a warning comparison**, use [the warning adapter](../analysis/warnings/example.py). A primary forecast CSV cannot tell the scorer what your model would have predicted after a bulletin disappeared. This adapter scores the alternative editions too.

~~~sh
python wxbench.py matched --omni --model analysis/warnings/example.py --out ../candidate --stress
python wxbench.py matched --omni --csv ../candidate/options.csv --out ../csv-check --stress
~~~

Copy the adapter outside the package before editing. Use only trusted Python files. Compare models within the same feed and alert rule. Keep the option IDs, cutoffs, fallback, event records and missing-file lists. See [warning model and CSV instructions](../analysis/warnings/README.md).
