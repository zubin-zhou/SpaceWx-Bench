# Run SpaceWx-Bench

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

[Load data](../README.md#load-the-dataset) · [Evaluate a model](../README.md#evaluate-your-model) · [Reproduce results](../README.md#reproduce-the-paper) · [Extended workflows](WORKFLOWS.md)

[Forecast and storm replay](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Frozen.zip) · [SUVI and LASCO C2](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Images.zip) · [Reproduction guide](FROZEN.md)

Use Python 3.11 from the repository root. Choose a new output folder for each run. The standalone starter includes its own walkthrough.

## 1. Verify the paper offline

Run **python wxbench.py catalog** for the forecast and replay mapping. R1 uses D7 storms, R2 uses D6 radio flux and R3 uses D5 flare days. [Migrate older adapters](TASKS.md#commands-and-compatibility) before using this edition.

~~~sh
python wxbench.py replay --tasks R2 R3 --out ../solar
~~~

With Python 3.11 and NumPy, open **../solar/scores.csv** to inspect both comparisons. For a complete offline data check, run **python wxbench.py offline --cache ../observations --audit ../inputs.json**. This installs the included Wind, PSP and JPL inputs. See [remaining provider files](ACCESS.md).

~~~sh
python wxbench.py doctor
python wxbench.py coverage
~~~

Both commands use the standard library. The first checks readiness. The second reads the saved predictions and event records. It does not fit a model. Look for these counts from the historical proxy in Table 6.

| Service | Timely intervals | Repeats | Storms warned (of 104) | Test false hours |
|---|---:|---:|---:|---:|
| Bulletin | 64 | 35 | 29 | 1,080 |
| History | 56 | 26 | 30 | 897 |

**Why do the counts differ?** Each storm contributes at most one hit. History reaches seven storms missed by Bulletin and loses six that Bulletin reached. A warning counts when it comes at least 12 hours before onset. Coverage and lead time answer different questions.

Inspect [events.csv](../analysis/frozen/events.csv) by onset and model. A notice of at least 12 hours counts as a timely storm warning.

For a breakdown by duration, peak Kp and notice on shared storms, run `python analysis/decisions/notice.py`. This uses the current package and the standard library.

## 2. Choose a question

| Goal | Command after setup | What to check |
|---|---|---|
| Recompute the two-run bounds (Table 8A) | `python wxbench.py coverage --solve` | On the observed dates the range is −6 to +5 storms. The corresponding utility range is −81 to +429 hours. |
| Explore validation rules and costs (Figure 5) | `python wxbench.py tradeoff --out ../curve` | Open **../curve/report.html** to compare false hours and coverage. |
| Score the D7 reference (Table 14) | `python wxbench.py run --tasks D7 --out ../trial` | **../trial/run/primary.csv** reports Brier loss 0.044433 on 4,840 targets at 24 h. |
| Test the R1 model interface on bundled OMNI | `python wxbench.py trial --omni --out ../demo` | **../demo/verified.json** checks model and CSV agreement. The example predicts 22 storms at 834 false hours. |

Use **NumPy 2.2.6** for these four paths. Install it once with `python -m pip install numpy==2.2.6`. Check the exact environment with `python wxbench.py doctor solve` or `python wxbench.py doctor omni`.

**Keep three quantities separate.** The matched alert rule allows 127 of 2,559 quiet validation targets per service (5% rounded down). False hours count flagged quiet targets in the test window, three hours each. A separate 5% cap limits how many bulletin files may be removed each year. Paired replay removes the same files from both services and applies their respective fallbacks.

## 3. Bring a predictor

This example fits one model, then evaluates forecasts for D7 and warnings for R1 with retrospective OMNI measurements.

```sh
python -m pip install numpy==2.2.6
python wxbench.py link --model analysis/warnings/example.py --out ../example-trace
```

Inspect `summary.json` for scores and `calls_by_path.csv` for individual decisions. Copy the example outside the checkout and edit the model. The [model and CSV guide](MODEL.md) covers exported inputs, scoring and shared outages.

## 4. Rebuild from provider files

Review the [input terms and cache instructions](SNAPSHOT.md) first. To prepare all seven tasks from a full checkout, run the following commands from the repository root.

```sh
python -m pip install -r ml/requirements-scalar.txt
python snapshot.py --cache ../observations --all --prepare ../training
```

Keep the cache private. For one task or the historical storm comparison, see the [provider walkthrough](PROVIDER-GUIDE.md).

## Verify the tables

Run **python analysis/roster/compare.py** for Table 3 (expanded, 120 entries) and Table 14 (fixed, 87 entries). The two sets yield 580 of 1,190 and 263 of 585 distinguishable pairs, respectively.

Use **python wxbench.py paper --resample --out ../results** to reconstruct the paired tests and exact proxy outage ranges. Add **--all-pairs** for the OMNI comparisons.
