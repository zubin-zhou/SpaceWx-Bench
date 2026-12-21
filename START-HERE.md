# From a forecast to a storm warning

Use Python 3.11 in the extracted starter or repository root. The commands below operate on local files. Installing packages may require a connection. Use a new output folder for each run and keep your models and private inputs outside the package.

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

**For a forecast score**, start from [the forecast adapter](examples/example.py). Return one prediction per call. Alternatively use the template and keep every **call_id**, including repeated target times.

~~~sh
python wxbench.py export --tasks D7 --format csv --out ../features
python wxbench.py run --tasks D7 --model examples/example.py --out ../custom
python wxbench.py score D7 --csv ../custom/run/D7/calls.csv --out ../rescored
~~~

The first command exports features and keys. For your own CSV, fill the prediction column and join by **call_id** before scoring. Use only training and validation records when fitting or choosing settings. See [forecast scoring](docs/EVALUATION.md) for fold and range checks.

**For a warning comparison**, use [the warning adapter](analysis/warnings/example.py). A primary forecast CSV cannot tell the scorer what your model would have predicted after a bulletin disappeared. This adapter scores the alternative editions too.

~~~sh
python wxbench.py matched --omni --model analysis/warnings/example.py --out ../candidate --stress
python wxbench.py matched --omni --csv ../candidate/options.csv --out ../csv-check --stress
~~~

Copy the adapter outside the package before editing. Use only trusted Python files. Compare models within the same feed and alert rule. Keep the option IDs, cutoffs, fallback, event records and missing-file lists. See [warning model and CSV instructions](analysis/warnings/README.md).

## 4. Rebuild from provider files

| Goal | Input and check | If a file is missing |
|---|---|---|
| Refit the R1 proxy | Put the 16 OMNI2 files and 138 compressed monthly responses in one folder. Run `python wxbench.py doctor proxy --source ../inputs`. | Match [these registered editions](analysis/history/data/input_manifest.csv) using the [rebuild guide](analysis/history/REBUILD.md). The monthly digest uses decompressed bytes. |
| Rebuild D1, D2 or D3 | Use `python wxbench.py doctor D2 --cache ../observations` with a parent folder containing D2. Substitute D1 or D3 as needed. | The [access guide](docs/ACCESS.md) covers all 249 provider files and two bundled trajectory tables. Start with D2 for a 16-file example. |

Install [proxy requirements](docs/requirements/proxy.txt) or [D1–D3 requirements](docs/requirements/scalar.txt) in a separate environment for the selected route. With verified proxy inputs, run `python wxbench.py trial --source ../inputs --out ../proxy`. The example gets 36 storms at 1,818 false hours. **The paper's proxy comparison, the example predictor and the bundled OMNI trial use different models or inputs.** Their scores need not match.

Add **--json** to any doctor command for the full list of problems. Exit code 0 means the checked prerequisites match. Code 1 indicates a problem. The command does not download data, run models or change input files. It checks the ZIP manifest after extraction. In a checkout it checks the requested prerequisites without verifying the whole Git tree. Use a matching historical edition for a changed file. If the original cannot be recovered, identify the new version and report that comparison separately.

[Data card](docs/DATA_CARD.md) · [Source terms](SOURCES.md) · [Version verification](docs/RELEASE.md) · [Task definitions](docs/TASKS.md) · [Citation](CITATION.cff)

