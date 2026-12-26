# Run SpaceWx-Bench

Use Python 3.11 from the repository root. Choose a new output folder for each run. The standalone starter includes its own walkthrough.

## 1. Verify the paper offline

Run **python wxbench.py catalog** for the forecast and replay mapping. R1 uses D7 storms, R2 uses D6 radio flux and R3 uses D5 flare days. [Migrate older adapters](docs/TASKS.md#commands-and-compatibility) before using this edition.

~~~sh
python wxbench.py replay --tasks R2 R3 --out ../solar
~~~

With Python 3.11 and NumPy, open **../solar/scores.csv** to inspect both comparisons. For a complete offline data check, run **python wxbench.py offline --cache ../observations --audit ../inputs.json**. This installs the included Wind, PSP and JPL inputs. See [remaining provider files](docs/ACCESS.md).

~~~sh
python wxbench.py doctor
python wxbench.py coverage
~~~

Both commands use the standard library. The first checks readiness. The second reads the saved predictions and event records. It does not fit a model. Look for these counts from the historical proxy in Table 6.

| Service | Timely intervals | Repeats | Storms warned (of 104) | Test false hours |
|---|---:|---:|---:|---:|
| Bulletin | 64 | 35 | 29 | 1,077 |
| History | 56 | 26 | 30 | 894 |

**Why do the counts differ?** Each storm contributes at most one hit. History reaches seven storms missed by Bulletin and loses six that Bulletin reached. A warning counts when it comes at least 12 hours before onset. Coverage and lead time answer different questions.

To inspect a case, filter [storms.csv](analysis/decisions/storms.csv) to the same onset for **bulletin** and **history**. Start with 30 October 2025. A positive **timely_bins** value means the storm was covered. Compare **notice_h** only for shared hits. Join [episodes.csv](analysis/decisions/coverage/episodes.csv) by **onset** for storm intensity. Divide **peak_thirds** by three for peak Kp.

For a breakdown by duration, peak Kp and notice on shared storms, run `python analysis/decisions/notice.py`. This uses the current package and the standard library.

## 2. Choose a question

| Goal | Command after setup | What to check |
|---|---|---|
| Recompute the two-run bounds (Table 8A) | `python wxbench.py coverage --solve` | On the observed dates the range is −6 to +5 storms. The lower bound stays positive in 0 of 999 date resamples. |
| Explore validation rules and costs (Figure 5) | `python wxbench.py tradeoff --out ../curve` | Open **../curve/report.html** to compare false hours and coverage. |
| Score the D7 reference (Table 23) | `python wxbench.py run --tasks D7 --out ../trial` | **../trial/run/primary.csv** reports Brier loss 0.044440 on 4,840 targets at 24 h. |
| Test the R1 model interface on bundled OMNI | `python wxbench.py trial --omni --out ../demo` | **../demo/verified.json** checks model and CSV agreement. The example predicts 23 storms at 894 false hours. |

Use **NumPy 2.2.6** for these four paths. Install it once with `python -m pip install numpy==2.2.6`. Check the exact environment with `python wxbench.py doctor solve` or `python wxbench.py doctor omni`.

**Keep three quantities separate.** The matched alert rule allows 127 of 2,559 quiet validation targets per service (5% rounded down). False hours count flagged quiet targets in the test window, three hours each. A separate 5% cap limits how many bulletin files may be removed each year. Paired replay removes the same files from both services and applies their respective fallbacks.

## 3. Bring a predictor

This example fits one model, then evaluates forecasts for D7 and warnings for R1 with retrospective OMNI measurements.

```sh
python -m pip install numpy==2.2.6
python wxbench.py link --model analysis/warnings/example.py --out ../example-trace
```

Inspect `summary.json` for scores and `calls_by_path.csv` for individual decisions. Copy the example outside the checkout and edit the model. The [model and CSV guide](docs/guides/model.md) covers exported inputs, scoring and shared outages.

## 4. Rebuild from provider files

Review the [input terms and cache instructions](docs/SNAPSHOT.md) first. To prepare all seven tasks from a full checkout, run the following commands from the repository root.

```sh
python -m pip install -r ml/requirements-scalar.txt
python snapshot.py --cache ../observations --all --prepare ../training
```

Keep the cache private. For one task or the historical storm comparison, see the [provider walkthrough](docs/guides/providers.md).

## Verify the tables

Run **python analysis/roster/compare.py** for Table 3 (expanded, 120 entries) and Table 23 (fixed, 87 entries). The two sets yield 585 of 1,190 and 264 of 585 distinguishable pairs, respectively.

Run **python wxbench.py paper** with Python 3.11 to verify saved results. Check D3 DLinear (97.739 km/s) and 264 of 585 open comparisons. Add **--resample** with NumPy 2.2.6 to recompute 444 D1–D3 contrasts, the D6 intervals and the 59 storm groups in Table 6C. [Table guide and training code](analysis/paper/README.md).

