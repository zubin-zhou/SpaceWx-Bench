# Research code by question

For historical ZIPs containing .provider entries, [restore the selected inputs](../PROVIDERS.md#retrieve-a-single-study) before running the study. Use full restoration for studies without a separate command.

## Find a study

For the paper's main result, use [the offline walkthrough](../docs/START-HERE.md). For earlier studies, choose a question below. Their calendars and alert rules can differ from the paper's.

| Research question | Study folders |
|---|---|
| [Which dates and labels enter the score?](coverage/) | 9 studies |
| [Which inputs and updates add predictive value?](updates/) | 9 studies |
| [Which warnings survive missing reports?](warnings/) | 9 studies |
| [How reliable are comparisons and audits?](ranking/) | 7 studies |
| [Do forecasts transfer across periods and targets?](generalization/) | 13 studies |

## Run a supporting study

Some studies depend on the original file layout and byte offsets. Download [the archived study checkout](https://github.com/zubin-zhou/SpaceWx-Bench/archive/7da7f681baba21ddf11004156d7cdbb2e50ba82b.zip) and extract it separately. Run these commands from that extracted root with Python 3.11. Use the current checkout for the paper and normal scoring.

~~~sh
python -IBS replay.py prepare ../spacewx-studies
cd ../spacewx-studies
~~~

This offline command restores and verifies the original study paths. Run the commands in the study guides there. For example, the grouped folder **warnings/onsets** becomes **experiments/onsets**. Standalone ZIPs keep their own instructions.

## Shared code

The primary evaluation and package import these directories directly. You can use the main CLI without preparing a study workspace.

| Purpose | Directories |
|---|---|
| Forecast inputs and baselines | development, controls, neural, kp, resource, replication, forecast-audit |
| Event decisions and shared outages | boundary, choice, decisions, episodes, linked, thresholds |
| Scoring and comparison | certify, comparisons, fair, findings, records, unified, validation, value |
| Packaging and reference data | support |

## Inspect saved results

Run from the repository root with Python 3.11. Each script reads the tables in its own folder.

| Question | Command |
|---|---|
| How do coverage filters and archive choice affect the scores? | `python experiments/comparisons/evidence.py` |
| How do two R1 services compare under shared file loss? | `python experiments/findings/quick.py --verify` |

<details>
<summary>All study protocols, additional commands and data sources</summary>

## Supporting workflows

Use the prepared workspace for the commands below.

[Task registry](../docs/TASKS.md) · [Scores, outages and physical references](../experiments/unified/scope/README.md)

[Paper and figure guide](../paper/README.md) · [Protocol sensitivity](../experiments/unified/stability/README.md) · [Later decisions](../experiments/unified/decision/README.md)

Use the numbered tasks T1 (Kp), T2 (X1+ flare days) and T3 (F10.7) with python analysis/tools/benchmark.py core --out numbered. T2 uses training rows matched to entrants. The core is a small example with six T1 services. Rebuild the paper's eleven-service study and the paired time analysis from the repository root in an x64 MSVC tools shell.

~~~sh
python analysis/tools/benchmark.py study --out scores
python experiments/unified/time/run_all.py time-out
~~~

[Time blocks, omissions and fixed actions](../experiments/unified/time/README.md) · [Figures and tables](../paper/README.md#locate-the-evidence)

**Start with the [three-task evaluator](unified/README.md).** From the full repository root use Python 3.11 and NumPy 2.2.6. Run `python analysis/tools/benchmark.py all --out examples` to compare and replay two sample submissions on KP, D5 and D6. Run `python analysis/tools/benchmark.py matrix --out core` to check the separate 48-pair development comparison with the broader D5 fit. The checkout and current comparison kit use joint KP calibration. KP demo and compare accept --per-lead for separate caps.

## Additional studies and tools

[Ranking reliability, additional services, event definitions and external tasks](ranking/reliability/README.md). From the full repository root run `python experiments/reliability/replay.py trial-reliability` with Python 3.11 and NumPy 2.2.6. This uses archived predictions and external pair tables. The linked instructions describe separate refits and required data versions. Use the full repository for the protocol sweep and annual decision tests.

[Forecast versions and matched backup interventions](certify/options/README.md) · [Radio service comparisons](certify/options/tables/d6/summary.csv) · [Preference intervals](certify/options/tables/grid/rosters.csv)

[Paper evidence and 240 Kp minimum differences](../experiments/certify/shared/README.md) · [Shortlist by objective](../experiments/certify/shared/gates.csv). In the full checkout run `python experiments/certify/shared/verify.py`. The base kit covers the original calendars and model interface.

[Explore detection curves, false coverage and outage-aware training](warnings/cost/README.md) on the same calendars.

[Public Kp and D5 comparison](fair/README.md) keeps the same outages for every entry. Conditional Kp audits can change the eligible set when the protected roster changes.

[First score](../docs/START.md) · [Reproduce a figure](../docs/REPRODUCE.md) · [Python package](../spacewx/README.md) · [Examples](support/examples/README.md)

For the paper, start with [boundary](boundary/README.md) for shared losses across services and policies, [choice](choice/README.md#add-one-service-with-a-csv) for entering a service or **development/ridge** for the five rosters. The **pairs** study supports the separate [task protocols](../paper/Protocols.pdf). For comparisons on explicit train, validation and test partitions start with **development**, then **neural**. **stressnet** evaluates selected models on the same missing files. Its [order study](warnings/stressnet/orders/README.md) changes which candidates enter validation first.

The table links to each study's entry document. Run commands from the working directory given there. Some studies store data or scripts in separate archives. Keep task-specific source terms and original cutoffs.

## Start with a model or a paper result

| Directory | Study |
|---|---|
| [boundary](boundary/README.md) | Joint warning bounds, same-size score controls and fallback checks |
| [choice](choice/README.md) | Winner, protected files, warnings and transfer under common interruptions |
| [development/ridge](development/ridge/README.md) | Five rosters, matched controls and per-lead false-alert checks |
| [development](development/README.md) | Dated train, validation and test folds |
| [neural](neural/README.md) | Neural and classical baselines with CPU costs |
| [stressnet](warnings/stressnet/README.md) | Shared outages and model selection |
| [pairs](warnings/pairs/README.md) | Comparing models on one shared list of missing reports |
| [checks](ranking/checks/README.md) | Task protocols, Appendix O |
| [decisions](decisions/README.md) | Task protocols, scoring and participant examples |
| [access](ranking/access/README.md) | From one missed update to a scored PyTorch forecast |

## Common reports, delivery and fallback

| Directory | Study |
|---|---|
| [linked](linked/README.md) | Does a forecast update still help if a bulletin goes missing? |
| [episodes](episodes/README.md) | How much does it matter *which* updates go missing? |
| [joint](warnings/joint/README.md) | Can one delivery history overturn several results? |
| [thresholds](thresholds/README.md) | Where can a forecast decision change? |
| [arrival](updates/arrival/README.md) | What remains of an update when different files can arrive late? |
| [action](warnings/action/README.md) | Does the service still improve if a bulletin is late? |
| [audit](ranking/audit/README.md) | Can one late report change all the scores? |
| [kp](kp/availability.md) | Bulletin availability and fallback |
| [vintages](updates/vintages/README.md) | Which copy was eligible? |
| [time-transfer](generalization/time-transfer/README.md) | Can a ranking survive a change of service? |
| [transfer](generalization/transfer/README.md) | Does a forecast update survive a change of archive? |
| [archive-transfer](generalization/archive-transfer/README.md) | Transferring archived forecasts to the calendar |
| [records](records/README.md) | SpaceWx-Bench · What must a forecast archive keep? |
| [review-intervals](ranking/review-intervals/README.md) | Which single measurement could decide first place? |
| [scalar-fallback](coverage/scalar-fallback/README.md) | Scoring all issues with a scalar fallback |

## Geomagnetic observables and alerts

| Directory | Study |
|---|---|
| [refresh](updates/refresh/README.md) | D2 · Which observation should a forecaster update? |
| [models](updates/models/README.md) | D2 · Is the more accurate forecast worth more as an update? |
| [onsets](warnings/onsets/README.md) | Are more onsets detected early at the same false alert burden? |
| [alerts](warnings/alerts/README.md) | Day-level warning costs and spacecraft coverage |
| [entry](ranking/entry/protocol.md) | Distinct events behind repeated positive windows |
| [dst-history](generalization/dst-history/README.md) | Dst at +24 hours across two periods |
| [magnet](coverage/magnet/README.md) | Independent MagNet coverage replay |
| [ap](generalization/ap/README.md) | Next-day Ap forecasts |
| [replication](replication/README.md) | Combine an issued Kp bulletin with model probabilities |
| [increment](updates/increment/README.md) | Measuring conditional forecast value |

## Solar wind, coverage and transfer

| Directory | Study |
|---|---|
| [wind-history](generalization/wind-history/README.md) | Wind at +72 hours across two periods |
| [c5-input-gaps](coverage/c5-input-gaps/README.md) | D3 input gaps |
| [c5-missing-truth](coverage/c5-missing-truth/README.md) | D3 missing verification |
| [calendar-selection](coverage/calendar-selection/README.md) | What changes when input requirements exclude forecast dates? |
| [training-coverage](coverage/training-coverage/README.md) | Can training on incomplete inputs help on those dates? |
| [coverage-masks](coverage/coverage-masks/README.md) | Historical forecast gaps in SpaceWx-Bench |
| [coverage-robustness](coverage/coverage-robustness/README.md) | How sensitive is a forecast ranking to the fallback? |
| [streams](generalization/streams/diagnostics.md) | Diagnosing the matched solar wind comparison |
| [direction](updates/direction/README.md) | What did continued updating buy? |

## Products, timing and forecast revisions

| Directory | Study |
|---|---|
| [radio](generalization/radio/README.md) | D6 · Observed 10.7 cm radio flux |
| [flare](generalization/flare/curation.md) | Catalog conventions for D5 |
| [outlook](generalization/outlook/README.md) | Three full days before the UTC day begins |
| [fractions](updates/fractions/README.md) | How much of a forecast update should count? |
| [learning](updates/learning/protocol.md) | Does the revision history add information beyond the latest forecast? |
| [inspection](ranking/inspection/README.md) | What would you check first? |
| [decade](generalization/decade/curation.md) | Historical DAYTDF selection |
| [dispatch](warnings/dispatch/curation.md) | Resolving calendar and archive questions |
| [evening](updates/evening/curation.md) | Two WMO headings and one unexpected omission |
| [seven](generalization/seven/curation.md) | Matching a later issue and its targets |
| [continuity](warnings/continuity/audit.md) | Offline statistics for checking coverage |
| [epochs](generalization/epochs/blend.md) | Does the old prediction help in a mixture? |

</details>
