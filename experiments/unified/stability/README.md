# How far does a strict KP lead travel?

This retrospective extension uses the fixed [matrix](../matrix/PLAN.md), the existing three-seed forecasts and the same joint calibration on 2024 negatives. No service or protocol was selected for its performance on these tests. The [design](DESIGN.md) records the planned checks, including sensitivity to one disturbance cluster. The years denote incomplete evaluation windows. A pair in each window counts separately. These are overlapping scenario analyses.

![Same-pair stability across four scores and twelve protocols](stability.png)

## What changed

In the reference setting (adjacent positive bins, any timely alert, at most two missing runs, 5% of eligible files), independent extrema establish 13 strict leads. Shared outages establish 28 out of 110. Requiring at least two or three extra hits leaves 17 or 11. A strict lead here is a guarantee over this finite outage family. It carries no confidence level.

| Change from reference for H | All strict | Same direction among the 15 additions | Zero endpoint without both signs | Both signs | Strict opposite |
|---|---:|---:|---:|---:|---:|
| None | 28 | 15 | 0 | 0 | 0 |
| Group with a 24 h quiet gap | 55 | 14 | 0 | 1 | 0 |
| First bin only | 9 | 1 | 4 | 10 | 0 |
| Four runs | 8 | 1 | 2 | 12 | 0 |
| Unlimited runs | 3 | 0 | 0 | 15 | 0 |
| 24 h gap and first bin only | 4 | 0 | 3 | 11 | 1 |

The first-bin survivor is text over tree in 2025. The four-run survivor is tab over multi in 2025. No reference lead survives all twelve H protocols. Even at two runs, the combined change to 24 h grouping and first-bin scoring reverses tab over patch in 2025. Treat event definition and notice policy as scientific choices. Counts alone can hide changed winners.

- [All 48 cells](out/summary.csv) · [All 5,280 intervals](out/grid.csv) · [28 reference edges](out/edges.csv) · [Same-pair tracking](out/tracking.csv) · [False-hour intervals](out/false_hours.csv)
- Group 3 uses consecutive positive 3 h bins. Group 24 joins nearby positive bins until eight quiet bins separate them. Both ends must be observed. Recompute the onset and require 12 h notice for each credited alert. Only first credits the onset bin alone. Negative targets alerted at either lead count once, in hours.
- Cost 0 denotes H alone. Other rows directly optimize cH − F. With the reference outage and credit rules, 8, 10 and 12 of the same 15 leads persist at c of 24, 48 and 96 hours per hit. These exchange rates illustrate sensitivity. They have no economic calibration. Hmin and Fmin are differences on the same minimizing list, likewise for max. A lower endpoint can favor model b. File indices are zero-based within task and year in [the calendar](../matrix/out/files.csv). Blank lists mean intact inputs.
- [Cluster omissions](out/omit.csv) remove all reference hit contributions within one group at a time, joining adjacent reference episodes across fewer than eight quiet bins. This retains boundary episodes already scored in the reference. The file calendar, cap and negative targets stay fixed. Only H is reoptimized. In 851 tests across 32 and 27 groups, 11 of 15 additions and 3 of 13 prior leads can lose strictness after one omission. These groups need not be independent physical storms.

## How much does optimization add?

[Algorithms](out/algorithms.csv) · [Intervals and witnesses](out/methods.csv) · [Sampling](out/samples.csv) · [Timing](out/timing.csv)

For H and two runs, the span bound certifies 22 leads. The segment bound certifies 28 and matches all 220 endpoints numerically. For U at 48 hours it certifies all 50 strict leads and matches 219 endpoints. This is empirical equality on these cases. The segment bound supplies no general attainability guarantee. The exact optimizer returns file lists and works for other run caps. At four runs the available basic bounds certify 3 H leads and 10 U leads, compared with 8 and 27 exact. Segment and span are two-run methods and are excluded from that comparison.

Greedy finds 62 of 63 possible H reversals for two runs and matches both endpoints on 96 of 110 pairs. Sampling 10,000 masks per window finds 50.2 reversals on average (47–55 across 20 seeds). This is a search diagnostic. Failure to find a reversal does not certify a lead. The existing [D6 control](../matrix/out/benchmark.csv) already recovers the five two-run leads by pairing within lead.

## D5 under identical training access

[Service scores](out/d5_scores.csv) · [Pair intervals](out/d5_pairs.csv) · [Entrant-matched forecasts](aligned)

Keep the published baseline for replication. Full refits on 2,832 rows reproduce its probabilities to within 1e-5. Matched uses only the 1,062 eligible rows without masking. Entrant also blanks the same six development cells as the public export. At each step refit ridge, boost and MLP with the same checkpoints and recalibrate on the intact 2024 validation days. The latest rule stays fixed. Both matched fits yield zero strict H leads, five two-way reversals and two strict negative-false-day leads across twelve pairs. The published H count was zero with seven reversals. Changing the training population moves four H intervals and eight false-day intervals. Masking alone changes one day-state alert and no interval. The two windows have only 13 and 9 positive days.

From the repository root or extracted comparison kit, supply an entrant-matched reference as an ordinary prediction file. Ridge, boost and mlp are available.

~~~sh
python analysis/tools/benchmark.py prepare D5 --out d5
python analysis/tools/benchmark.py compare D5 --data d5 --predictions experiments/unified/stability/aligned/mlp.csv --against experiments/unified/stability/aligned/ridge.csv --out matched
python analysis/tools/benchmark.py replay D5 --report matched --out checked
~~~

## Archive shape and late recovery

[Fixed counts](out/layouts.csv) · [Pairs](out/layout_pairs.csv) · [File lists](out/shifts.csv) · [Duration controls](out/durations.csv) · [Call scenarios](out/scenarios.csv)

NOAA slots absent from IEM comprise 27/662 files in nine runs and 5/542 in four. Both fit the file cap and exceed two runs. With those exact counts, whole-day rotations preserving run lengths give 28 + 36 strict H leads across 280 and 266 masks. Allowing arbitrary positions and lengths with the same exact run counts leaves 3 + 19. At most two runs at those file counts gives 20 + 19. The two-run and observed shapes are different families. Rotations here exclude intact inputs. Duration controls keep run starts and the same shifts while clipping run lengths.

Original-position deletion leaves strong-event hits unchanged. Targeting slots 24–48 h before the onset of episodes peaking at Kp ≥ 7 reduces strong hits by up to two in 2025 and one in partial 2026. Only six and four such episodes were observed. This deliberately label-informed stress test has no prospective interpretation.

Delay scenarios withhold the specified files until 6, 12, 24 or 48 h after their scheduled slot, then allow reuse within the original candidate chain. In 2025 a six-hour delay changes the selected rank on 153 calls relative to permanent deletion. The modified-clock, matched-copy and WMO checks only cover six archived services. The matched-copy control retains the deletion schedule and substitutes IEM probabilities where the same call and slot exist, falling back to the original copy for two unmatched 2026 calls. It changes alert flags on five 2025 calls. WMO uses the entire alternate archive. Neither archive records first receipt. Permanent-deletion guarantees cannot be transferred to delayed recovery. No new independent window was scored. See [the existing historical shortlist comparison](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/reliability/tables/audit1/delta.csv) for limits on model selection.

## Verify with the complete repository

From the repository root with Python 3.11 and NumPy 2.2.6, check 10,560 shared endpoints and 851 omission witnesses without compiling. The second command rebuilds all tables using the matrix engine on Windows x64 with MSVC on PATH, including an independent right-to-left dynamic program. Choose a new destination. Timing varies.

~~~sh
python experiments/unified/stability/check_lists.py .
python experiments/unified/stability/run_extension.py . new-study
~~~

The rebuild uses the supplied refit.npz. For optional CPU retraining set EXPERIMENTS to the absolute experiments directory and run refit.py in a scratch folder followed by export_d5.py. The recorded fit used Python 3.11.14, NumPy 2.4.2, scikit-learn 1.8.0 and torch 2.12.0.dev20260307+cu128 on CPU. Different libraries may change fits. Run figure.py in this directory with Matplotlib to redraw the heatmap.
