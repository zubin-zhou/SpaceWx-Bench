# Experiment guide

**Replay IDs.** R1 pairs D7 storm alerts, R2 replays D6 radio flux and R3 replays D5 flare days. The stable protocol codes are T1, T3 and T2, respectively. Use the [migration table](TASKS.md#commands-and-compatibility) for older results.

For grouped studies, [prepare the original study paths](../experiments/README.md#run-a-supporting-study) before running historical commands. The [main CLI](START-HERE.md) runs directly in the checkout.

[Overview](../README.md) · [Data access](ACCESS.md) · [Paper guide](../paper/README.md)

Run commands from the repository root unless a section specifies the standalone kit.

## Reproduce the storm comparison

Use the [paper index](REPLAY-MAP.md) for the frozen evaluation. The separate studies below use their own fitting dates and thresholds.

Run from the extracted starter or repository with Python 3.11. The first command needs no packages, internet access or provider data.

~~~sh
python wxbench.py coverage
~~~

On the historical proxy, Bulletin flags 64 timely intervals covering 29 storms. History flags 56 covering 30. Seven short storms gain a warning and six storms lose one. [Inspect events](../analysis/decisions/storms.csv) and [compare rules](../analysis/decisions/README.md).

**[Run a verified example](START-HERE.md#2-choose-a-question)** with **python wxbench.py trial --omni --out ../demo** after installing NumPy 2.2.6. This uses the retrospective feed. To reproduce the proxy fits from 108 local files, use **--source ../inputs** in place of **--omni**. Study the four model families and the 39-storm update test offline with **coverage** above.

| Goal | Command | What to expect |
|---|---|---|
| Verify the main example from records | python wxbench.py coverage | 29 → 30 events at matched validation use |
| Recompute paired bounds with NumPy | python wxbench.py coverage --solve | −6 to +5 on the observed dates |
| Fit the D7 reference with NumPy | python wxbench.py run --out ../trial | 0.044433 Brier loss over 4,840 targets |
| [Explore coverage and false hours](../analysis/warnings/README.md#explore-the-main-result-offline) | python wxbench.py tradeoff --out ../curve | Open report.html for all allowances and delays |
| [Score your model offline](../analysis/warnings/README.md#try-your-model-offline) | python wxbench.py matched --omni --out ../example_omni | Table 6 retrospective inputs, 22 and 21 events for the references |
| [Score a model on the historical proxy](../analysis/warnings/README.md) | python wxbench.py matched --study ../study --out ../matched | Prepare the registered proxy inputs once |
| [Test a custom warning service](REPLAY.md) | python wxbench.py storm --out ../warnings | A different calibration and fallback example |

Use NumPy 2.2.6 for scoring. Install it with **python -m pip install numpy==2.2.6**. Only the proxy fit needs the [108 original files and extra packages](../analysis/warnings/README.md#prepare-private-inputs-once). Output folders must be new. For new forecasts, use the [model and CSV guide](START-HERE.md). Keep a record of the commit or ZIP checksum, data versions, inputs, validation rule and fallback. These public dates support research comparisons. They are visible to model developers.

## Fit a reference model

Run at the package root with Python 3.11. The first command checks stored evidence offline. The last fits and scores the D7 ridge reference on a CPU.

~~~sh
python wxbench.py check
python -m pip install numpy==2.2.6
python wxbench.py run --out ../trial
~~~

Expect **0.044433 Brier loss** in **../trial/run/primary.csv**. [Use your own model or CSV](START-HERE.md) · [Get D1–D3 inputs](ACCESS.md) · [Understand the seven tasks](DATA_CARD.md)

## Reproduce the matched warning comparison

Bulletin reaches 29 storms in 64 timely intervals, History 30 in 56. At 48 hours of notice the respective counts are 14 and 12. See [event records, code and controls](../analysis/decisions/README.md).

~~~sh
python analysis/decisions/check.py
python analysis/decisions/check.py --intervals
~~~

The first command requires only standard Python. The second uses NumPy for the paired intervals. The analysis also checks how accurately a forecast predicts the depth and timing of a Dst storm.

## Explore the separate common-ceiling comparison

This interactive example keeps strict cutoffs and leaves some validation slots unused. The outlook detects 23 storms here. Use the matched comparison above for the main event results.

Open [the offline event report](../analysis/history/index.html) in a browser after extracting the package. For a fresh copy and four CSVs, run this at the root using Python 3.11 and the standard library.

~~~sh
python analysis/history/replay.py --out storms
~~~

Open **storms/index.html** and change the number of false alarm hours you would accept per extra detection. At 8.2 hours History and Bulletin tie. At 18 hours History and the model using both additions tie for first place among four fixed services. At 48 hours History leads. This changes the value assigned to a hit and keeps forecasts and thresholds fixed.

**allocation.csv** separates repeated alerts for one interval from repeated detections of one storm. **policies.csv** reports hits, false hours and differences from Bulletin in each window and overall. For a credit c the gain is c times delta_hits minus delta_false_h. **events.csv** and **summary.csv** retain the original Bulletin and History comparison.

 Start with 21 April 2025 at noon UTC. Of 17 storms gained over Bulletin, 12 received more than 24 hours of notice. The replay also lost two. Event identities, counts, issue times and notice come from the released storm records. The report uses stored false hours and Brier losses. [Rebuild from observations](../analysis/history/REBUILD.md) to repeat model fitting. To score a new predictor on the archival inputs, use the next example.

## Test a predictor on D7 and R1

Use a fresh Python 3.11 environment. Run these commands at the root of the extracted starter or repository. After setup the comparison runs offline on a CPU. Choose a new output path each time.

~~~sh
python -m pip install numpy==2.2.6
python analysis/primary/try_forecast.py --replay --out trial
~~~

Open **trial/overview.html**. The example fits a ridge model using the bulletin and lead time. It scores 9,664 forecasts, checks which of 104 storms received a timely warning and finds the shared file losses that most change the hit gap against Fusion. Fusion adds a measurement-based probability.

| Check | What to expect in the standard example |
|---|---|
| D7 forecast error | Brier loss 0.044416 on 4,840 targets at 24 hours |
| R1 warnings after recalibration | 22 timely hits and 813 false alarm hours over both windows |
| R1 hit gap, example minus Fusion | From −1 to +1 in 2025 and −2 to +2 in 2026 |

[Try your own model or three CSVs](REPLAY.md) · [Score ordinary forecasts](EVALUATION.md) · [Check the historical study](../analysis/history/README.md)

## Check the common-ceiling history study

~~~sh
python analysis/history/check.py
~~~

The strict joint ceiling allows different validation usage. On the SWPC proxy, adding history increases coverage from 24 to 30 storms and saves 45 false hours. Its 24-hour Brier loss rises from 0.044416 to 0.045003. The coverage difference spans −1 to +9 under two shared runs per year.

The standard example uses the original product. The proxy study recomputes measurement inputs and recalibrates the services. Use each study's own reference when comparing hits. [See the inputs, checks and rebuild requirements](../analysis/history/README.md).

## Verify the paper

The starter and checkout include the aggregate checks. Use [the evidence map](../analysis/evidence/README.md) for individual figures and tables. To reproduce full fits or evaluate new entries, see the [analysis guide](../analysis/README.md).

~~~sh
python analysis/audit.py
python analysis/audit.py intervals
python analysis/audit.py matched
python analysis/evidence/check.py
~~~

D4–D7 and R1–R3 run offline after setup. D1–D3 require [249 provider files and two bundled JPL tables](ACCESS.md). Check [data use and credit](../SOURCES.md) and [record the training and pretraining sources](RELEASE.md) before sharing results. The [reference scores](../analysis/primary/results/primary.csv) use fixed historical splits.

## More ways to start

| Goal | First step | Requirements |
|---|---|---|
| See what changes a score | Open [Evidence.html](reports/Evidence.html) locally and switch years | Browser, no network |
| Check the primary comparisons | Run python analysis/audit.py | Kit or checkout, standard Python 3.9+ |
| Check coverage and archive effects | Run python experiments/comparisons/evidence.py | Python 3.9+, included tables |
| Score a forecast | Run python analysis/tools/adapter.py --out first | Python 3.11, NumPy 2.2.6 |
| Compare two services | Open [Explore.html](reports/Explore.html) locally and change the credit per hit | Browser, no network |
| Fit the Dst models | Follow the [D2 selection guide](../experiments/comparisons/external/README.md) | Full checkout, verified D2 data, wind series and LightGBM |

The **analysis/tools/adapter.py** walkthrough uses separate D7 and R1 adapter functions. Open **first/scores.csv**. D7 measures probability error. R1 counts extra timely detections relative to Linear. Use [the linked replay](REPLAY.md) for one shared predictor against Fusion. In 2025 the default example ties on the intact archive. Depending on which files are missing, the difference ranges from −2 to +5 hits.

[Submit a model](START-HERE.md) · [Notebook](../examples/walkthrough.ipynb) · [Prepare observations](ACCESS.md) · [Versions and attribution](RELEASE.md)

## What changes a model comparison?

**Hold the forecasts fixed.** Requiring a complete day of external solar wind history retains 74.5% of the overlapping Dst calls and 43.1% of severe times. The LightGBM lead over ridge is 0.610 nT overall and 0.506 nT with complete native inputs. The external condition leaves 0.007 nT. On the selected calls, substituting the three common fields changes each RMSE by less than 0.001 nT. The shift concentrates in 2024. This history rule belongs to our downstream Dst test.

![Forecast coverage and model gaps](../paper/illustrations/atlas.png)

**Compare at the same validation budget.** On the original product, Fusion (Combined in the tables) catches 16 storms missed by Always Native, loses 19 and shares five. It saves 318 false hours. Against Bulletin, Combined gains one storm, loses two and saves 57 false hours. In the full checkout run **python analysis/audit.py warnings --out ../warnings** to rebuild the 104-event comparison. [Read the event counts](../analysis/policy/results/r1_event_sets.csv).

**Hold the warning rule fixed.** A bulletin-only rule calibrated in 2023 detects 9 of 36 storms in 2024 using NOAA records and 15 with Iowa Environmental Mesonet records. On eligible issue slots shared by both archives, each detects nine storms with 498 false alarm hours. In 2025 some shared values differ. [Yearly contrasts](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/coverage/atlas/archive/common.csv) · [Archive methods](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/coverage/atlas/archive/README.md)

## Seven development tasks and three service evaluations

[Technical reference](technical/README.md) · [Task registry](TASKS.md) · [All folds](../experiments/resource/registry.csv) · [Image-only Surya comparison](../experiments/resource/surya/README.md) · [CSV interface](../experiments/certify/README.md)

| Development task | Verification | Reliability evaluation |
|---|---|---|
| D1 Wind field magnitude | RMSE at 72 h | — |
| D2 Dst | RMSE at 24 h | — |
| D3 Cross-spacecraft speed | Orbit-weighted RMSE in each direction | — |
| D4 Kp bulletin updates | Brier by cycle, clock and label | Supplies the outlook matched to D7 |
| D5 Flare outlooks | Daily X1+ probability | R3 merges three updates and uses matched training rows |
| D6 F10.7 | MAE at 21, 45 and 69 h | R2 keeps complete issues |
| D7 Combined Kp | Brier at 24 and 48 h | R1 pairs leads and counts one hit per event |

The [join table](../experiments/resource/bridge.csv) maps each development decision to its test option count. Paper R1, R2 and R3 correspond to T1, T3 and T2. D7 uses KP in the development CLI. The legacy all and matrix commands retain the wider D5 training fit.

## Which cases entered the score?

For the paper's D3 comparison on Solar Orbiter, average the orbit-weighted RMSE over three seeds. PatchTST leads ridge by 4.75 km/s on all 419 verified targets and trails by 3.54 km/s on the 304 with complete histories. Inspect [both directions and subsets](../analysis/paper/data/seedorbits.csv) or [the per-orbit squared errors for the full calendar](../analysis/paper/data/D3.csv).

The separate [model comparison](../experiments/comparisons/modern.csv) reports a lead of 5.53 km/s and a deficit of 3.61 km/s for the same two subsets. Use the three-seed results above to reproduce Section 4.1.

The [transfer comparison](../experiments/comparisons/transfer.csv) retains every scheduled request. Unverified outcomes stay out of the loss. Missing inputs remain in the primary evaluation. The reversal on Solar Orbiter persists under equal weight per row. None of the three time-series models switches sides in the reverse transfer.

![Ridge advantage changes with sample selection and transfer direction](../paper/illustrations/backup.png)

## More information or a better model?

The same input can help two model families by different amounts. In five of 13 overlapping comparisons the difference in information gain between LightGBM and ridge survives Holm correction. Two of these have opposite point estimates. In the three radio-flux comparisons both models benefit. [Inspect the interaction checks](../analysis/history/README.md).

For Dst, making the 18-hour history six hours more recent reduces ridge and LightGBM errors by 0.930 and 0.882 nT. Both improve in all three years. The advantage over switching models is 0.378 nT for ridge (95% paired interval −0.024 to 0.747). In 2024 the gain for ridge was 0.698 nT, below the 0.823 nT from switching to LightGBM on the older inputs. For the Wind magnetic field, extending the history from six to 24 hours changes which model leads. [Input windows and intervals](../experiments/comparisons/windows.csv) · [Reference losses](../experiments/findings/matrix.csv)

![Paired RMSE changes on the Wind and Dst tasks](../paper/illustrations/inputs.png)

## What happens to the warnings?

On the original product, at 48 false hours per hit, Fusion gains 111 hours against Always Native in 2026 but scores −36 against silence. A different logistic service, Linear, scores +84. [Compare information, alert policies and service choices](../analysis/README.md). A single file can also replace another issue. Given the target and printed-time filters, the [WeatherBench-X selector](../experiments/comparisons/external/replay.py) recovers all 21,557 ordered Kp links, including 12,539 backup references. [Check the file counts](../experiments/comparisons/links.csv) · [Compare scores, hits and false hours](../experiments/comparisons/translation.csv)

**Why store backups?** Even two services with identical first choices and terminal forecasts can change order under shared interruptions. The exact audit returns the files responsible. In the eleven-service comparison, shared failures identify 28 strict hit orderings across 110 comparisons, up from 13 with separate bounds. The segment bound also matches all 220 hit endpoints. For the score with false alarm costs, one of its upper bounds exceeds the achievable difference by three hours. [Compare solvers and endpoints](../analysis/history/README.md). These apply to the observed storms. None of the 28 directions held in 95% of time resamples.

For flare days the [missing forecast rule](../experiments/comparisons/zero_rule.csv) changes mean Brier loss in different directions in the two windows. For radio flux, neglecting later uses of the same file changes first place for 10,715 of 287,840 two-run placements in a seven-service check. The [average cost](../experiments/comparisons/regret.csv) is just 0.000148 sfu.

## Reproduce the results

[Figure and table map](../paper/README.md) · [Verification and refits](REPRODUCE.md) · [Training guide](START.md) · [Guided checks](../experiments/comparisons/README.md) · [Task notebooks](DATASETS.md) · [All experiments](../experiments/README.md)

The starter includes the reported aggregates and four offline development tasks plus all three replays. D1–D3 need matching provider files to score new predictions. Keep original observations and individual predictions private. The software license applies to the code. [Source notices and terms](../SOURCES.md) govern the datasets.


Additional studies and diagnostic commands

[Paper guide](../paper/README.md) · [Seven-task results](../experiments/resource/README.md) · [Added baselines and earlier windows](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/coverage/atlas/README.md) · [Data card](DATA_CARD.md) · [Metadata](dataset.jsonld)

Use fresh output directories. Extracting tables needs only the standard library.

~~~sh
python analysis/tools/benchmark.py tables --out tables
python analysis/tools/benchmark.py audit --out review
python analysis/tools/benchmark.py enter D7 --out development
python analysis/tools/benchmark.py enter R3 --out alerts
~~~

For a new service, inspect **alerts/report/summary.csv** and replay a limiting case from **alerts/report/witnesses.json**. The scorer applies the same file losses and alert rules to both services.

Open **review/README.md** for the version audit and replay. **tables/table3.csv** reconstructs the 13 displayed panels and 102 numeric entries of the detailed model comparison. **tables/cells.csv** identifies the source of each entry. In **tables/matrix.csv**, compare history with TimesFM, bolt and chronos2 on the same available target history. The other ridge can use all allowed task predictors. [Edit one model file](../experiments/value/entry.py) and pass it with `--model my.py`. D4–D7 and R1–R3 work offline after setup. D1–D3 need [verified upstream editions](../experiments/value/README.md#which-editions-can-i-obtain).

## Which rankings hold?

For R1, 28 of 110 hit comparisons stay strict across the default interruptions. None retains the original direction in 95% of 999 resamples of 27-day blocks. Removing unmatched bulletin slots on their actual dates reverses only one hit comparison. Those slots describe archive differences. No receiver logs are available to estimate outage frequencies.

Holding the validation false-alert count fixed while changing the lead allocation preserves 12 of the 28 comparisons under all three settings. At 48 false hours per hit, 18 agree with hit order, nine become unresolved and one reverses. [Matched comparisons](../experiments/findings/matched.csv) · [False alarm tradeoffs](../experiments/findings/costs.csv)

[Inspect the archive comparison](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/coverage/atlas/archive/common.csv) · [Comparison with prior resources](../experiments/value/COMPARISON.md)

## Supporting datasets and controls

The development splits and upstream studies below support separate experiments. Use --per-lead with KP demo or compare for a separate allowance at each lead. This control yields 17 strict leads among 30 core comparisons. Joint calibration is the default in the repository and comparison kit.

## Per-lead control experiments

Two services issue the same probabilities on every intact Kp call. Change only what happens when an older bulletin becomes the active input. Either service can now win. At 48 false-alert hours per timely detection, their score difference ranges from **−24 to +48** equivalent hours in the 2025 window and **−18 to +93** in 2026. The sign change concerns the combined score. [Check the backup example](../experiments/certify/options/README.md) or [train from versioned CSVs](../experiments/certify/options/README.md#use-the-version-export-with-your-own-model).

**Per-lead thresholds, six services.** Separate score ranges certify 8 of 30 strict detection leads. Accounting for the [files each event depends on](../experiments/certify/shared/method_summary.csv) recovers all 17 found under shared outages, but only 19 of 30 exact worst margins. [Read the paper and check each table](../paper/README.md#locate-the-evidence).

**When does intact ranking miss every winner?** At equal list size, Top-K loses on at least one legal list in 11 of 48 historical settings. Ten occur at the strictest validation cap and none at the default 5%. Five persist without Base as a candidate. [Check the same-window comparison and threshold controls](../experiments/certify/rosters/README.md).

When screening on [shifts of archive gaps](../experiments/certify/replay/README.md), using a backup changes which services survive screening. This control uses archive shifts for selection as well as evaluation. Its 2025 shortlist matches intact Top-K.

## One outage, two ways to judge a forecast

In the 2025 geomagnetic warning replay, Residual detects **29** episodes to Linear's **26**. Remove 19 shared files and that becomes **24 to 25**. Residual also covers **126 fewer false target hours**. The same outage changes the detection ranking and shows why the cost of false alerts matters.

Give one timely hit the value of 48 false-alert hours. Comparing services on the same outage instead of allowing each its own worst or best list narrows the shortlist from **3 to 2** in 2025 and **5 to 2** in 2026. The 2025 exclusion has only six hours of margin. [Inspect all 24 settings](../experiments/certify/options/tables/grid/gates.csv). On [radio flux](../experiments/certify/options/tables/d6/summary.csv), sharing files within each lead already gives the same shortlist as sharing across leads.

From the checkout or extracted comparison kit, use Python 3.11 and a fresh output folder. Replace KP with D5 for flare days or D6 for radio flux.

~~~sh
python -m pip install numpy==2.2.6
python experiments/certify/run.py demo KP --out trial-kp
~~~

Read `trial-kp/report/summary.csv` for the margins and `trial-kp/report/witnesses.json` for the files and alerts. Run `python experiments/certify/shared/verify.py` to check the 240 published Kp minima.

## Datasets

| Tasks | Forecast | Data for new scores |
|---|---|---|
| [D1](../experiments/support/examples/notebooks/D1.ipynb) · [D2](../experiments/support/examples/notebooks/D2.ipynb) · [D3](../experiments/support/examples/notebooks/D3.ipynb) | Wind magnetic field, Dst, cross-spacecraft wind speed | [Matching local editions](DATASETS.md#verify-local-editions) for formal scores. [Practice offline](START.md#local-scalar-training). |
| [D4](../experiments/support/examples/notebooks/D4.ipynb) · [D5](../experiments/support/examples/notebooks/D5.ipynb) · [D6](../experiments/support/examples/notebooks/D6.ipynb) | Three-hour Kp, X1+ flare peak day, F10.7 radio flux | Derived records included |
| [KP](../experiments/support/examples/notebooks/KP.ipynb) | Combine a D2 classifier and D4 bulletins | Combiner inputs included |

[Train or submit a model](DATASETS.md#use-a-model) · [Reference scores](LEADERBOARD.md) · [Neural baselines and costs](../experiments/neural/README.md) · [Python API](../spacewx/README.md)

For bulletin models, [controlled training inputs](../experiments/controls/README.md) screen two archive dates and isolate the clock flag. [Dst history controls](../experiments/episodes/replication/README.md) evaluate the role of the last reading.

## Explore the evidence

- [Detection curves and warning costs](../experiments/warnings/cost/README.md) show what changes as the outage budget grows.
- [Ranking and policy sensitivity](../experiments/choice/README.md) documents the fixed-roster comparisons.
- [Other protocols and studies](../experiments/README.md) use their own calendars and eligibility rules.

The [paper guide](../paper/README.md) maps figures to data. The [study index](../experiments/README.md) covers other comparisons. Keep restricted inputs local and follow [source terms](../SOURCES.md). [Citation](../CITATION.cff) · [Code licence](../LICENSE) · [Contributing](../.github/CONTRIBUTING.md)
