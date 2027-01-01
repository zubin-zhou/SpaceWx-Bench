# Compare warnings on a fixed calendar

[Common KP, D5 and D6 workflow](../certify/README.md) accepts the fixed id,p submissions described here and provides an independent witness replay.

[Explore detection curves, false coverage and outage-aware training](../warnings/cost/README.md) on the same calendars.

**Which service retains more warnings if both experience the same interruption?** Choose Kp or flare days. The public comparison uses every allowed list, including the intact record. Changing the forecasts cannot change that set. The [conditional audit](../boundary/README.md) instead asks what can happen while preserving rankings or specific false alerts. Do not compare conditional minima from different rosters as public scores.

## Get an offline report

From the repository or [extracted kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/studies/SpaceWx-Bench-Choice.zip), use Python 3.11 and NumPy 2.2.6. No compiler, server or training is needed for these two reports. Use fresh output folders.

~~~sh
python experiments/choice/entrant.py fair --out kp
python experiments/fair/flare.py fair --out days
~~~

Open **kp/index.html** or **days/index.html**. Switch between English and Chinese. The default comparisons are Residual minus Linear and MLP minus latest. The service called fallback in CSV files is Base in the paper.

| Output | How to read it |
|---|---|
| scores.csv | Each row shows intact and minimum hits plus intact and maximum false coverage. These extremes may use different lists. Kp false coverage counts each negative target once in hours. D5 uses false days. |
| paired.csv | Minimum and maximum of first minus second on one list at a time. A positive minimum for hits means the first service detects more on every allowed list. The two endpoints and the extremes for false coverage may use different lists. |
| Panel JSON | The exact file array, zero-based witness indices, event starts and notice in hours. min_cases reports losses and gains separately. Pair endpoints give the actual two outcomes. |
| validation.json or selection.json | Frozen thresholds and input hashes. Only the validation negatives set thresholds. Later rates may exceed that allowance. |

A panel's calendar digest covers its sorted UTC slots, physical filenames, deletion cap, run limit and step. A run has a strict 12-hour step. Delete up to floor(5% of files) in at most two runs, including no deletions. Test outcomes, candidate predictions, rank order and false alarms do not filter these lists. Compare only on matching calendars, targets, clocks, rule and validation budget. Every task has a separate file index. One file can participate in multiple forecasts.

## Submit one or two models

For either task, use prepare, example and fair with the same script. Replace example with your own fitting code when ready. Train on train.csv and predict every row of queries.csv, keeping the given IDs. Write exactly two columns named id,p with a finite probability in [0,1] per ID. Order is arbitrary. A forecast has to be available for each fallback option. The service must depend only on the supplied inputs for that update. Do not fit on submission rows. The evaluator cannot verify training history.

~~~sh
python experiments/choice/entrant.py prepare --out data
python experiments/choice/entrant.py example --data data --out my.csv
python experiments/choice/entrant.py fair --predictions my.csv --out mine
python experiments/fair/flare.py prepare --out daily
python experiments/fair/flare.py example --data daily --out my-days.csv
python experiments/fair/flare.py fair --predictions my-days.csv --out my-report
~~~

Add **--against other.csv** to either final command to compare two local models. Use **--rate 1**, **--rate 5** (default) or **--rate 10** for the validation false-positive percentage. No submissions are uploaded. For Kp only, **--compare** names a built-in opponent and **--policy rolling** on both prepare and fair changes the validation and test calendar. Refit per calendar. See [Kp inputs and clocks](../choice/README.md#add-one-service-with-a-csv).

For D5, train.csv contains the three eligible header updates per known 2023 day. Fit on value_0 through value_3 and cycle. Blank inputs stay missing. The 8,869 queries cover the 2024 validation period and two test windows, including older histories and all local masking patterns with surviving input. Repeated inputs can share predictions. The example uses the latest available R3+ probability. All-empty histories receive the training frequency. The daily target is an edited X1+ flare peak label. An alert requires any eligible probability strictly above the service cutoff. The cutoff is calibrated against validation-day maxima. Only issues at least 12 hours before UTC day start count. The fourth update provides only 11.5 hours. Missing truth is excluded from both positive and negative counts. The Brier column averages the squared probability error across three updates per known day, then over known days. R3+ is a proxy. These scores do not establish a radio blackout. D5 and Kp share dates and bulletins and supply no independent replication.

## Rebuild the paper evidence

~~~sh
python experiments/fair/test_fair.py
python experiments/fair/rebuild.py --out study
~~~

The first command checks small exhaustive cases, duplicate and constant submissions, swapped inputs, D5 round trips and single-file deletion results. The second also needs C++17 for the joint count. It checks the published tables and 144 earlier model rows. Timings are measured afresh. To verify the compact D5 inputs, run **python experiments/fair/make_days.py** from the full checkout. It uses the [frozen forecasts](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/stressnet/README.md) and the full development inputs. In the kit, days.json.gz contains the reproducible option bank. No training is needed.

| Question | Results |
|---|---|
| What was fixed on validation? | [Choices and cutoffs](tables/decision/selection.json). Compare 6 services and an extension mixing Linear into Base at 25%, 50% and 75%. Guarded thresholds enforce each validation limit under every permissible interruption. |
| Which choice transfers? | [All rows](tables/decision/scores.csv), [paired gaps](tables/decision/contrasts.csv), [witnesses](tables/decision/witnesses.json). Floor maximizes minimum hits. Intact maximizes intact hits. Ties use fewer worst merged false hours, then fixed model order. The Brier selector minimizes intact Brier loss. The first two differences compare independent totals, hits_min and hits_max instead optimize a paired gap. |
| Does stratifying by surviving coverage help? | [Pooled vs availability](tables/drift/availability.csv). Separate each lead into bulletin present or exhausted, applying the validation cutoff for the surviving state, with pooled fallback for empty strata. |
| How dependent is the result on individual events? | [Peak Kp in thirds and minimum files per event](tables/cross/events.csv) and [remove each quiet group from scoring](tables/cross/leave_group.csv). Blank minimum means an intact miss or no feasible deletion. Losses from different examples cannot be added. |
| How do D5 alerts transfer? | [Daily counts](tables/cross/scores.csv), [selection](tables/cross/selection.json), [2025](tables/cross/2025.json), [2026](tables/cross/2026.json). Validation selects by intact hits, breaking ties by worst false days. The learned controls use the second stored checkpoint of ridge, boosting and MLP (seed 17). |
| Is a common file pivotal? | [2025](tables/cross/shared-2025.json), [2026](tables/cross/shared-2026.json). The cross-task calendar joins slot and filename, then takes the union. Under restoration, each example has two records per task, before and after restoring that file. A shared interruption can also cover unrelated failures. |
| How often do both hit counts fall? | [Exact frequencies](tables/cross/frequency.csv) grouped by deleted count and runs. These represent uniform sampling within a specified stratum only. Loss sums include gains with negative signs. |
| Does a shortlist suffice? | [Fixed lengths](tables/short/screen.csv). Screen 1% rounded up, ranking by Brier damage or sum of individual hit losses. Break ties in generator order. random_top_pct is the probability of drawing any optimum uniformly without replacement at that budget. The local time.csv separates calendar and table setup from repeated queries including ordering. |

We use the [same input and attribution rules](../choice/CREDIT.md) and [source terms](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/SOURCES.md). These are retrospective tests. The selected models, outage limits, forecasts, event definitions and clocks matter. No receiver logs or independent future period are included.
