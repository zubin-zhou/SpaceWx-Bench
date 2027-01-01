# Forecast scores on the paper calendars

Run **python analysis/roster/compare.py** for Table 3 (expanded, 120 entries) and Table 14 (fixed, 87 entries). The two sets yield 580 of 1,190 and 263 of 585 distinguishable pairs, respectively.

For the initial set below, run **python wxbench.py paper** or open the [scores for all models](../analysis/frozen/primary.csv). Lower loss is better. Each row shows the smallest observed loss on its task. The open comparison allows different inputs. See the [paired tests](../analysis/paper/README.md) before interpreting a lead.

| Task | Verified | Metric | Ridge | Open leader | Loss |
|---|---:|---|---:|---|---:|
| D1 | 671 | RMSE nT | 4.370 | channel_attention | 4.222 |
| D2 | 8,760 | RMSE nT | 22.431 | CatBoost | 21.936 |
| D3 | 768 | RMSE km/s | 101.140 | DLinear | 97.739 |
| D4 | 4,840 | Brier | 0.044346 | ridge | 0.044346 |
| D5 | 598 | Brier | 0.034895 | mlp | 0.034748 |
| D6 | 3,012 | MAE sfu | 11.316 | Direct27 | 10.140 |
| D7 | 4,840 | Brier | 0.044433 | mlp | 0.043769 |

D3 weights orbits equally within each transfer direction, then averages directional RMSE. D7 scores only 24-hour forecasts in this table. [Follow one model into the warning replay](START-HERE.md#3-bring-a-predictor) for the change in targets and fallback.

## Separate development comparisons

**For new comparisons**, use the [screened, constant-clock splits](../experiments/controls/README.md) and [68 scores](../experiments/controls/scores.csv). The printed-time reference below retains two bulletins whose archive dates postdate the training freeze. The main Kp study applies a separate filter.

For further comparisons, see [the choice study](../experiments/choice/README.md) and [calendar differences](DATASETS.md#which-kp-calendar-should-i-use). These development scores use a separate fitting contract.

[Shared outage study](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/stressnet/README.md) · [All paired ranges](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/stressnet/results/ranges.csv) · [Joint counts](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/stressnet/results/joint.csv)

[Neural models, costs and paired comparisons](../experiments/neural/README.md) · [Scores](../experiments/neural/results/scores.csv) · [Validation and training costs](../experiments/neural/results/cost.csv)

[All 150 scores](../experiments/development/reference.csv) · [Validation choices](../experiments/development/manifest.csv) · [Task definitions](DATASETS.md)

The table below covers two introductory baselines. See the neural comparison above for additional architectures, paired intervals and timing. Both introductory baselines issued on every scheduled row. Lower loss is better. These are internal reproducibility checks, with no third-party entries. Each line compares the same decisions and verified targets. The table shows both mission directions, the first test period at the last update for each bulletin task and the shortest lead for each multi-lead task. All clocks, labels, leads and periods remain in the CSV. Never average across tasks.

| Task and panel | Verified / due | Loss | Train mean | Selected ridge |
|---|---:|---|---:|---:|
| D1 | 671 / 692 | RMSE nT | 4.33635 | 4.36987 |
| D2 | 8,760 / 8,760 | RMSE nT | 24.97857 | 22.43092 |
| D3 PSP to Solar Orbiter | 419 / 522 | RMSE km/s | 151.60776 | 109.96603 |
| D3 Solar Orbiter to PSP | 349 / 818 | RMSE km/s | 98.64934 | 92.31399 |
| D4 2025 header cycle 3 GFZ | 2,656 / 2,656 | Brier | 0.05340 | 0.05124 |
| D5 2025 header cycle 3 edited | 328 / 332 | Brier | 0.03810 | 0.03660 |
| D6 21 h | 1,004 / 1,004 | MAE sfu | 77.96722 | 7.95055 |
| KP 2025 header 24 h GFZ | 2,664 / 2,664 | Brier | 0.05324 | 0.05160 |

The constant is the fold's weighted training average, including for MAE. It is a basic check. In D1 it beats the example ridge. Solar activity changes sharply between D6 development and test. The full scorer also compares persistence, which achieves **7.71414 sfu** at 21 h and beats the example ridge. Differences here have no uncertainty or significance guarantee. For conclusions about report loss use the separate [paired experiment](START.md#compare-models-on-the-same-missing-reports).

## Reproduce

Run at the extracted root with CPython 3.11 and NumPy 2.2.6. The first command covers the four packaged tasks. The second uses all seven entries after [preparing](START.md#local-scalar-training) local/D1, local/D2 and local/D3. Compare the two files under each output's summary directory with the linked CSVs for matching tasks. Small solver differences may affect the last decimals.

~~~sh
python experiments/development/board.py --offline --out offline
python experiments/development/board.py --local local --out all-tasks
~~~

Ridge uses weighted training means, scaling, missing indicators and a validation choice from 0.001, 0.1 and 1.0. Binary forecasts are clipped to [0,1]. Validation pools decisions within each fold. Test reporting uses the original scorer, separating D4/D5 period, clock, cycle and label, KP period, clock, lead and label, D6 lead and D3 direction. D1 and D2 pool the annual predictions on one frozen calendar per task. Unknown truth remains unverified. No test-based choice of method is made by the runner.

See [contributing](../.github/CONTRIBUTING.md) for reproducible comparisons.
