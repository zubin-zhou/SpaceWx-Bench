# From a forecast to a storm warning

**Train your own PyTorch model** with the [ML download](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-ML.zip) and [three-step guide](ml/README.md). Start with prepared D7 arrays, then score the same model on forecasts and warnings. For all seven tasks, follow the [local data setup](ml/README.md#prepare-all-seven-tasks).

[Compare two models](ml/README.md#can-the-test-calendar-separate-your-models) on the same calls, with paired intervals and detectable gains.

[Read the evaluation protocol](docs/PROTOCOL.md) for training cutoffs, annual inputs, service names and the frozen-classifier comparison.

Use Python 3.11 in the extracted starter or repository root. All examples work locally except the optional provider request with **--fetch**. Installing packages may require a connection. Use a new output folder for each run and keep your models and private inputs outside the package.

## Verify the tables

Run **python wxbench.py paper** with Python 3.11 to verify saved results. Check D3 DLinear (97.739 km/s) and 264 of 585 open comparisons. Add **--resample** with NumPy 2.2.6 to recompute 444 D1–D3 contrasts, the D6 intervals and the 59 storm groups in Table 5C. [Table guide and training code](analysis/paper/README.md).

## 1. Verify the paper offline

~~~sh
python wxbench.py doctor
python wxbench.py coverage
~~~

Both commands use the standard library. The first checks readiness. The second reads the saved predictions and event records. It does not fit a model. Look for these counts from the historical proxy in Table 5.

| Service | Timely intervals | Repeats | Storms warned (of 104) | Test false hours |
|---|---:|---:|---:|---:|
| Bulletin | 63 | 34 | 29 | 1,089 |
| History | 63 | 25 | 38 | 1,077 |

**Why do the counts differ?** Each storm contributes at most one hit. History reaches 12 storms missed by Bulletin and loses three that Bulletin reached. A warning counts when it comes at least 12 hours before onset. Coverage and lead time answer different questions.

To inspect a case, filter [storms.csv](analysis/decisions/storms.csv) to the same onset for **bulletin** and **history**. Start with 30 October 2025. A positive **timely_bins** value means the storm was covered. Compare **notice_h** only for shared hits. Join [episodes.csv](analysis/decisions/coverage/episodes.csv) by **onset** for storm intensity. Divide **peak_thirds** by three for peak Kp.

For a breakdown by duration, peak Kp and notice on shared storms, run `python analysis/decisions/notice.py`. This uses the current package and the standard library.

## 2. Choose a question

| Goal | Command after setup | What to check |
|---|---|---|
| Recompute the two-run bounds (Table 7A) | `python wxbench.py coverage --solve` | On the observed dates the range is +1 to +12 storms. The lower bound stays positive in 199 of 999 date resamples. |
| Explore validation rules and costs (Figure 5) | `python wxbench.py tradeoff --out ../curve` | Open **../curve/report.html** to compare false hours and coverage. |
| Score the D7 reference (Table 2) | `python wxbench.py run --tasks D7 --out ../trial` | **../trial/run/primary.csv** reports Brier loss 0.044440 on 4,840 targets at 24 h. |
| Test the R1 model interface on bundled OMNI | `python wxbench.py trial --omni --out ../demo` | **../demo/verified.json** checks model and CSV agreement. The example predicts 23 storms at 894 false hours. |

Use **NumPy 2.2.6** for these four paths. Install it once with `python -m pip install numpy==2.2.6`. Check the exact environment with `python wxbench.py doctor solve` or `python wxbench.py doctor omni`.

**Keep three quantities separate.** The matched alert rule allows 127 of 2,559 quiet validation targets per service (5% rounded down). False hours count flagged quiet targets in the test window, three hours each. A separate 5% cap limits how many bulletin files may be removed each year. Paired replay removes the same files from both services and applies their respective fallbacks.

## 3. Bring a predictor

### Trace one fit through D7 and R1

Use **retrospective OMNI** for this offline example. For the historical proxy comparison of 29 versus 38 storms use **coverage** in section 1. Run in the directory containing wxbench.py.

~~~sh
python -m pip install numpy==2.2.6
python wxbench.py link --out ../trace
~~~

Open **../trace/summary.json**. The first two rows below isolate the change of targets. The third adds the second lead. The fourth applies the shared fallback.

| Results in summary.json | Calls | Default ridge Brier |
|---|---:|---:|
| d7_primary_24h | 4,840 | 0.044440 |
| d7_paired_24h | 4,824 | 0.044385 |
| d7_paired_both | 9,648 | 0.044700 |
| r1_paired_both | 9,648 | 0.044675 |

Inspect **calls_by_path.csv**. Sixteen 24-hour targets lack a paired lead. Of the remaining calls, 9,018 must agree across the two scorers. The other 630 use the R1 fallback at 48 hours. The default is **Probability on OMNI** in Table 5, with 21 storms and 744 false hours. See **warning/events.csv** for notices and **warning/endpoints.csv** for exact outages. The adapter must give the same probability for an input whether scored alone or with other bulletin editions. The separate CSV test below checks row order.

### Try your own model

First run the bundled adapter. Expect 23 storms and 894 false hours. Then copy [example.py](analysis/warnings/example.py) outside this directory, edit its fitting or prediction function and supply your copy with **--model** and a fresh **--out** path. Only load code you trust.

~~~sh
python wxbench.py link --model analysis/warnings/example.py --out ../example-trace
~~~

### Inspect the training data

**Inspect a fold first.** From the package root, run this in Python with NumPy installed. D4–D7 use bundled inputs. For D1–D3, pass a second argument such as `wxbench.splits("D2", "../scalar/calendars")` after [rebuilding the calendars](docs/ACCESS.md). Iterate over all folds for a reported score.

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

### Check separate scoring and CSV round trips

These optional commands run the forecast and warning evaluations separately with the same [example](analysis/warnings/example.py). Use **link** above when you want both scores from one fit.

~~~sh
python wxbench.py run --tasks D7 --model analysis/warnings/example.py --out ../forecast
python wxbench.py trial --omni --model analysis/warnings/example.py --out ../warning
~~~

| Check | Where to look | What is being compared |
|---|---|---|
| D7 forecast | `../forecast/run/primary.csv` | Brier loss on 4,840 targets at 24 h. Submit all 9,664 calls. |
| R1 warning | `../warning/model/scores.csv` | 4,824 targets with both leads. Check storms covered and false hours together. The example reaches 23 storms at 894 false hours. |
| R1 replay | `../warning/verified.json` and `../warning/model/changes.csv` | The same predictions must give the same result after reversing CSV order. Inspect the individual storms gained and lost. |

**Python interface.** `candidates(task)` returns a dictionary from candidate names to fitting functions. Each `fit(train)` returns `predict(batch)`. Learn from `train.x` and `train.y`. Read `batch.x` in row order. Labels are hidden at prediction time. For this three-column example the inputs are a measurement probability, Kp in thirds (15 means Kp 5) and lead in hours. Check `batch.columns` before changing features. Return a one-dimensional array with one finite value per row. D4, D5 and D7 require probabilities in [0,1]. D6 requires nonnegative flux. Keep preprocessing inside each fit. The runner uses validation data to choose among candidates.

**CSV interface.** Use the forecast keys for D7. A separate R1 template lists the alternatives for every eligible bulletin. Generate it with `python wxbench.py matched --omni --template --out ../options`. Fill **id,p** using the provided IDs. Never transfer option IDs across feeds.

**For a forecast score**, start from [the forecast adapter](examples/example.py). Return one prediction per call. Alternatively use the template and keep every **call_id**, including repeated target times.

~~~sh
python wxbench.py export --tasks D7 --format csv --out ../features
python wxbench.py run --tasks D7 --model examples/example.py --out ../custom
python wxbench.py score D7 --csv ../custom/run/D7/calls.csv --out ../rescored
~~~

The first command exports features and keys. Keep the header **call_id,panel,issue_utc,target_utc,prediction**, preserve all keys and fill only the prediction column. Match by **call_id** even if row order changes. Use only training and validation records when fitting or choosing settings. See [forecast scoring](docs/EVALUATION.md) for fold and range checks.

**For a warning comparison**, use [the warning adapter](analysis/warnings/example.py). A primary forecast CSV cannot tell the scorer what your model would have predicted after a bulletin disappeared. This adapter scores the alternative editions too.

~~~sh
python wxbench.py matched --omni --model analysis/warnings/example.py --out ../candidate --stress
python wxbench.py matched --omni --csv ../candidate/options.csv --out ../csv-check --stress
~~~

Copy the adapter outside the package before editing. Use only trusted Python files. Compare models within the same feed and alert rule. Keep the option IDs, cutoffs, fallback, event records and missing-file lists. See [warning model and CSV instructions](analysis/warnings/README.md).

## 4. Rebuild from provider files

Skip this step for saved alerts or the OMNI example. To fit on the historical proxy, check the 154 provider files before starting. See the [rebuild guide](analysis/history/REBUILD.md) for source versions and the [recovery options](docs/ACCESS.md#if-verification-stops) if the archive changed.

~~~sh
python wxbench.py proxy --source ../inputs --audit ../inventory-proxy.json
~~~

This offline check writes a receipt even when files are missing. A nonzero exit means the cache is incomplete or differs from the registered bytes. Check **status** and **expected_sha256**. To request missing copies after reviewing [source terms](SOURCES.md), run the first command below. Skip it if you have the files. Install the proxy requirements linked below before running the second command.

~~~sh
python wxbench.py proxy --source ../inputs --fetch --audit ../retrieval-proxy.json
python wxbench.py doctor proxy --source ../inputs
~~~

**Already have D2?** Add `--reuse-d2 ../observations` to the proxy command to copy the 15 matching OMNI2 editions. Only 139 other inputs remain. Reuse works offline too. The helper checks up to three files at a time. Use `--workers 1` on a slow connection. [Rebuild both paths](docs/ACCESS.md#rebuild-both-paths) with a single Python environment.

The helper saves a file only after its digest matches. It never replaces a conflicting file. Retry interrupted requests with a new audit filename. For **different edition** or a provider revision, keep the newer copy separate and recover the registered version from an authorized archive. If that is impossible, report the refit as unavailable. You can still check the published event counts offline with `python wxbench.py coverage`.

| Goal | Input and check | If a file is missing |
|---|---|---|
| Refit the R1 proxy | Put the 16 OMNI2 files and 138 compressed monthly responses in one folder. Run `python wxbench.py doctor proxy --source ../inputs`. | Match [these registered editions](analysis/history/data/input_manifest.csv) using the [rebuild guide](analysis/history/REBUILD.md). The monthly digest uses decompressed bytes. |
| Rebuild D1, D2 or D3 | Use `python wxbench.py doctor D2 --cache ../observations` with a parent folder containing D2. Substitute D1 or D3 as needed. | The [access guide](docs/ACCESS.md) covers all 249 provider files and two bundled trajectory tables. Start with D2 for a 16-file example. |

Install [proxy requirements](docs/requirements/proxy.txt) or [D1–D3 requirements](docs/requirements/scalar.txt) in a separate environment for the selected route. With verified proxy inputs, run the following command from the full checkout or starter root.

~~~sh
python wxbench.py trial --source ../inputs --out ../proxy
~~~

Open **../proxy/verified.json**. Check that **feed** is **proxy**, then look under **coverage_and_false_hours**. The first two rows below reproduce the ridge comparison in Table 5. The third is the submitted example. The offline OMNI example uses a different measurement feed.

| Service key | Storms warned | False hours |
|---|---:|---:|
| Bulletin | 29 | 1,089 |
| History | 38 | 1,077 |
| User | 36 | 1,818 |

Use **coverage** for saved forecasts and **trial** to fit and replay the proxy services. See the [outage protocol](docs/PROTOCOL.md#what-makes-two-lost-files-consecutive) for the scheduled slots, archive gaps and independent count check.

Add **--json** to any doctor command for the full list of problems. Exit code 0 means the checked prerequisites match. Code 1 indicates a problem. The command does not download data, run models or change input files. It checks the ZIP manifest after extraction. In a checkout it checks the requested prerequisites without verifying the whole Git tree. Use a matching historical edition for a changed file. If the original cannot be recovered, identify the new version and report that comparison separately.

[Data card](docs/DATA_CARD.md) · [Source terms](SOURCES.md) · [Version verification](docs/RELEASE.md) · [Task definitions](docs/TASKS.md) · [Citation](CITATION.cff)

