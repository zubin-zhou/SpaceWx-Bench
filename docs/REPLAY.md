# Use one predictor for D7 and R1

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

[Start](../README.md) · [Ordinary forecasts](EVALUATION.md) · [Other tasks](START-HERE.md) · [Study with observation histories](../analysis/history/README.md)

D7 asks how close your probabilities are to the outcomes. R1 asks how many storms your service catches when it can fall back to an older bulletin. The linked runner applies one fitted predictor to the ordinary forecasts and to every eligible replacement. The evaluator controls the file losses, terminal fallback and alert calibration.

## First run

Use Python 3.11 and NumPy 2.2.6 from the folder containing wxbench.py. Each output path must be new.

~~~sh
python wxbench.py link --out ../trace
~~~

The same ridge fit scores 0.044433 at 24 hours and reaches 21 storms at 756 false hours on retrospective OMNI. Open **../trace/summary.json** for both scores and **../trace/calls_by_path.csv** for the 16 excluded targets and 630 fallbacks. Add **--model analysis/warnings/example.py** with a new output path to test an adapter. The example reaches 22 storms at 834 false hours. For the pair in Table 6 on the historical proxy, run **python wxbench.py coverage**.

## Choose a comparison

[Compare your model under the Table 6 rule](../analysis/warnings/README.md). Use **python wxbench.py matched --omni --out ../trial_omni** with the packaged retrospective probabilities. Add --model or --csv for your model. Use --study with locally prepared measurements for the historical proxy. In each run, changes.csv traces which events lose or gain a warning under one shared file list.

For Table 6 use **python wxbench.py coverage**. It uses the archived proxy observations, a common fallback and exactly 127 negative validation targets per model. **storm** below is a tutorial for user predictions on the retrospective inputs. Its first 23 hits use the example’s own fallback. Switching to the common fallback spends 155 negative validation targets. Recalibration brings its hit count to 22. These settings answer different questions.

## Optional tutorial with a different fallback

Work from the extracted starter or checkout root with Python 3.11 and NumPy 2.2.6. Each output directory must be new.

~~~sh
python analysis/primary/try_forecast.py --replay --out trial
~~~

Open **trial/overview.html**. The forecast uses the bulletin and lead time. Its 24-hour Brier loss is 0.044416 across 4,840 verified targets. Fusion, the ridge reference that adds a measurement-based probability, scores 0.044433. Positive gain in the forecast report means your entry reduced loss. Compare with the one-field calibrated bulletin as well. To isolate architecture effects, hold the input set fixed.

### Why the warning counts change

The two leads share 4,824 targets. On 630 of the 9,648 paired test calls, the archive has no eligible bulletin. Switching to the shared fallback changes the score distribution and can invalidate the old alert thresholds.

| Stage in stages.csv | On empty lists | Thresholds | Validation false alerts | Test hits | Test false hours |
|---|---|---|---:|---:|---:|
| D7 | Entry's prediction | Entry's | 111 | 23 | 942 |
| Base only | Shared fallback | Entry's | 155 | 24 | 996 |
| R1 | Shared fallback | Recalibrated with fallback | 127 | 22 | 813 |

The intermediate row exceeds the 127-target validation cap. Only the last row evaluates the shared R1 policy. The counts in the last two columns pool the two test windows. Both use one validation calendar, so count the validation alerts once. Sixteen unpaired test calls remain in D7.

The evaluator orders the 2024 negative scores from high to low at each lead. It takes the largest common rank at which at most 127 of 2,559 negative targets exceed either threshold. Only a strict exceedance triggers an alert. Ties can leave some of the 5% allowance unused.

### Which files change the result?

**endpoints.csv** reports your timely hits minus Fusion's. In 2025, the bulletin example leads 16 to 15 on the intact archive. Remove the two files listed on the minimum row for both services and the entry trails 14 to 15. The full attainable ranges are −1 to +1 in the 2025 window and −2 to +2 in the 2026 window.

The two services lose the same files. The cap is 5% of each window's files, rounded down, in at most two runs. Thresholds stay fixed. This file budget is separate from the validation allowance. The runner verifies both endpoints in each window by replay. These extremes bound the hit gap on this calendar. They do not give probabilities or bounds for other scores.

## Try your own Python model

~~~sh
python analysis/primary/try_forecast.py --replay --model examples/guide_model.py --out example
~~~

The [example adapter](../examples/guide_model.py) includes Fusion. The selected model matches the reference, so expect a zero hit gap at both endpoints. To try your own approach, copy this file and replace the factories in **candidates("D7")**. Load only Python files you trust.

1. Each factory accepts a training partition with **x**, **y**, **mask** and **weight**. It returns a function that maps a batch to a vector of finite probabilities in [0, 1].
2. The three columns of **x** are the Native measurement probability, the bulletin Kp in integer thirds and the lead in hours. Missing outlooks are NaN. Fit preprocessing on the training partition. A held-out batch has no supplied labels or weights.
3. The smallest validation Brier loss across both leads selects the factory, with dictionary order breaking ties. Keep predictions deterministic and independent of batch composition. Retain the selected fit across file replacements.

The separate [analysis/tools/adapter.py walkthrough](START-HERE.md) calls an R1 **fit** function and compares with Linear. The linked runner only uses **candidates("D7")** and compares with Fusion.

## Use predictions from another system

Generate the templates first.

~~~sh
python analysis/primary/try_forecast.py --replay --templates --out blank
~~~

Fill the last column in each file. Preserve the identifiers exactly. Rows may be reordered. A single test CSV leaves the model's answer to an older bulletin unknown.

| File | Rows | Fill |
|---|---:|---|
| calls.csv | 9,664 | prediction for each ordinary test call |
| valid.csv | 5,312 | prediction for each ordinary validation call |
| options.csv | 29,868 | p for each eligible bulletin ID, including backups |

**blank/data/queries.csv** gives the alternative inputs. Its bulletin_kp is physical Kp. Multiply by three and round to the nearest integer for the D7 convention. **blank/option_index.csv** maps IDs to files and priorities. Rank zero is the first eligible file. Use priority to check alignment only. Include all 8,311 validation and 21,557 test options. First-choice probabilities must agree with ordinary predictions to absolute tolerance 1e−7. Use identical precision across both paths because thresholds use strict comparisons.

~~~sh
python analysis/primary/try_forecast.py --replay --from-csv blank --out scored
~~~

To test this round trip without editing any files, replace **blank** with **trial** from the first command and choose another new output folder.

## Inspect and report

- **report/evaluation.md** compares probability errors and paired intervals conditional on the fitted models. **alignment.csv** pairs each eligible call with its ordinary and R1 predictions.
- **notice.csv** gives warning time in hours for 104 storms. Consecutive positive 3-hour targets form one event bounded by quiet observations. A forecast for any member must be issued at least 12 hours before onset to count. Zero means no timely alarm.
- **stages.csv** lists threshold pairs and outcomes by window. A false alert at either or both leads costs three hours per negative target. Utility U48 credits each hit with 48 hours and subtracts false hours.
- For a row of **endpoints.csv**, use **witness_key** to locate the files and changed events in **outage/witnesses.json**. In the raw report **other** denotes Fusion. The raw A/B order can change.
- **run.json** records hashes and the selected candidate or CSV route. Keep it with a [training and input declaration](RELEASE.md). The scorer checks submissions for consistency. It cannot verify how an external model was trained.

If a run fails, check the first reported key, restore missing rows from the templates and rerun in a new directory. Only a completed replay generates overview.html. Keep raw per-call outputs private unless their release is permitted.

**Looking for the 23 to 38 storm comparison?** Run **python analysis/history/check.py** for the released study tables. That comparison recomputed measurement inputs using an archived proxy and recalibrated the services. Its bulletin baseline caught 23 storms with 954 false hours. The 23-hit D7 row above uses a different missing-data policy and has 942 false hours.
