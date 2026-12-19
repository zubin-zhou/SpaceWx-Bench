# SpaceWx-Bench | Score a forecast or reproduce a result

Start with the [evidence map](evidence/README.md). For a complete submission run **python analysis/primary/try_forecast.py --out trial** in the offline starter or checkout. Read trial/report/evaluation.md, then see EVALUATION.md at the root for your own predictions. The paper source includes the aggregate checks only.

Use a fresh output path for each run. Start at the root of the full checkout or extracted SpaceWx-Bench-Start kit. The paper source alone also supports the first four checks. Use normal Python with assertions enabled. No account, key or network connection is needed after setup.

| Goal | Command from the root | What to expect |
| --- | --- | --- |
| Check scores and events | python analysis/audit.py | Standard library. Seven scores, 16 gains, 19 losses, 5 shared hits and two utility comparisons |
| Rebuild Table 3 | python analysis/audit.py intervals | Python 3.11 and NumPy 2.2.6. Seven paired intervals, adjusted p-values and detectable shifts |
| Recompute the matched comparisons | python analysis/audit.py matched | D2 paired contrasts, D6 validation choices, R1 event sets, exact file counts and provider rebuild receipts. [Guide and full replay](matched/README.md) |
| Verify the figures and shared losses | python analysis/evidence/check.py | Standard library. Seven tasks span 13 panels. Check the 2026 margin of 1 to 6 hits and 28 strict comparisons |
| Rebuild the warning services | python analysis/audit.py warnings --out ../warnings | Full checkout, same Python and NumPy. Reconstruct the policies and event counts from repository inputs |

Install the numerical dependency in a clean Python 3.11 environment with **python -m pip install numpy==2.2.6**.

## Score one prediction per deadline

~~~sh
python analysis/primary/bench.py example --tasks D7 --out demo
python analysis/primary/bench.py score D7 --csv demo/D7/calls.csv --out checked
~~~

Compare demo/primary.csv and checked/primary.csv. Both report the same 4,840 verified 24-hour forecasts. A positive ridge_minus_entry means your model reduces loss. The other lead stays in scores.csv. To enter your own forecasts, generate a blank file first.

~~~sh
python analysis/primary/bench.py template D7 --out calls.csv
~~~

Fill only **prediction**. Keep all 9,664 call IDs, panels and times intact. Enter probabilities between 0 and 1. Then run

~~~sh
python analysis/primary/bench.py score D7 --csv calls.csv --out run
~~~

Use run/primary.csv for the main score, run/scores.csv for coverage and run/receipt.json to identify the submission. Outputs remain local. The interface rejects missing or duplicated calls, changed identifiers and invalid values. Use **--help** after a command for its arguments. The runner finds its containing checkout automatically. For a separate source tree, put **--repo PATH** immediately after bench.py and point it at a trusted checkout.

## Other tasks and replay

D4 through D7 run offline. D1 through D3 need the provider editions described in the full checkout's SOURCES.md and docs/ACCESS.md. In the full checkout, use raw/D1, raw/D2 and raw/D3 for verified inputs. Inspect requirements with the first command. The remaining commands use local inputs.

~~~sh
python analysis/primary/bench.py inputs
python analysis/primary/bench.py inputs --sources raw
python analysis/primary/bench.py prepare --sources raw --out calendars
python analysis/primary/bench.py example --tasks D1 D2 D3 --calendars calendars --out scalar
~~~

Use the replay adapter for an alternative forecast for each eligible option. The evaluator supplies the terminal forecast when no option survives. Always Native is a separate policy control in the warning analysis. It keeps the measurement model on every call and selects thresholds again on the same validation budget. A standard entrant cannot change the terminal forecast.

~~~sh
python analysis/primary/bench.py replay --tasks R1 R2 R3 --out replay
~~~

Specify **--model PATH** for your own trusted Python adapter. See experiments/certify/README.md in the full checkout for option keys and rules.

## Trace the results

* **Tables 1 and 2.** [Registry](primary/results/registry.csv), [support](primary/results/support.csv), [13 panels](primary/results/panels.csv) and [seven primary scores](primary/results/primary.csv). Verification checks the reductions and all 87 populated model scores.
* **Table 3.** [Loss totals](primary/results/blocks.csv) cover 23,489 verified predictions. Each row identifies a task, direction, year stratum, ordered block and count. Sums are squared error for D1–D5 and D7 and absolute error for D6. D3 uses one block per orbit in each transfer direction. D6 groups three leads by target date. [The script](primary/intervals.py) recreates annual or directional resampling with 20,000 paired draws, including the centered test and seven-test Holm correction. It compares computed values to [the paper](primary/results/resolution.csv) within 1e-9. This starts from losses, so no provider observations, labels or individual predictions are needed. The D6 test uses flux levels. [Change prediction](primary/results/d6_change.csv) is exploratory.
* **Selection and transfer in Section 6.** [D2 selection](policy/results/d2_scores.csv), [D2 windows](primary/results/d2_windows.csv), experiments/comparisons/matrix.csv and experiments/forecast-audit/README.md in the full checkout. The D2 windows and D6 change rows are extracted from experiments/comparisons/order.csv and experiments/atlas/models/scores.csv.
* **Figure 4 and Table 5.** The warnings command runs the base replay, calibrates Always Native and verifies four regenerated tables against the released values. In warnings/paired/r1_scores.csv use scenario available and model Always_cal, Bulletin or Combined. In [the event sets](policy/results/r1_event_sets.csv) each row counts events with the listed detection pattern. Select available, Always_cal = 0, Combined = 1 and sum events to recover 16 gains. Bulletin covers 15. Comparing to Native, which switches routes, gives 18 gains and 8 losses in a separate fallback diagnostic.
* **Decision value.** Multiply hits by a chosen credit in hours and subtract false hours. At 48 hours per hit, silence scores 0. The Linear comparator uses a different fit, reported in [gap_services.csv](primary/results/gap_services.csv) under R1, pooled, linear and intact. The controlled trio identifies information effects. The wider roster compares complete systems.
* **Table 7.** Use [all admissible file sets](matched/results/r1_census.csv) for the positive shares, percentiles and extreme values. Filter [time resamples](matched/results/r1_utility.csv) to credit 48 for the intact differences and their time intervals. In the full checkout, after the warnings command, run **python analysis/matched/replay.py ../warnings** to regenerate both reference comparisons and exact counts. The [IEM scenarios](primary/results/gap_design.csv) have a different sampling design.

For the seven paper figures, use **python analysis/evidence/figures.py** with ReportLab. See [the evidence guide](evidence/README.md) for result tables. Earlier figure and table numbers in historical code or nested documents refer to their original analyses.
