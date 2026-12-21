# Calendar coverage and D3 policy comparisons

Use Python with Matplotlib 3.9.4. Run the command below from this folder after rebuilding the D1 and D3 calendars in INPUT and the D2 calendar in DST. Replace both directory names with the appropriate paths. The output stem produces a vector PDF with embedded fonts and a 300 dpi PNG.

```sh
python -B plot.py --d1 INPUT/d1/scores.json --d2 DST/study.json --d3 INPUT/d3/scores.json --out calendar
```

## Coverage

Each bar represents every scheduled issue within the task domain. Blue indicates that the historical input rule was satisfied. Orange indicates failure of that rule. Hatching marks a missing verifying observation in either group. The legend refers to inputs passing or failing the rule and targets being measured or missing. The distinction matters on Wind, where the 500 passing histories include nine unmeasured cases.

| Target | Input rule met, measured | Met, missing | Rule failed, measured | Failed, missing |
| --- | ---: | ---: | ---: | ---: |
| Wind | 491 | 9 | 180 | 12 |
| Dst | 8,055 | 0 | 705 | 0 |
| Solar Orbiter | 381 | 62 | 38 | 41 |
| PSP | 224 | 44 | 125 | 425 |

The D1 totals use `strata.calendar.counts`. D2 uses the strict tree's issuance and measured counts under `grid.native_tree_vs_strict_tree.strata.calendar.b`. D3 uses each target's `strata.calendar`, `strata.legacy` and `strata.added` records.

## D3 comparisons

The two right panels use `directions.{solo,psp}.relaxed_minus_strict.calendar`. Negative values favor the relaxed AR. Both methods revert to 400 km/s when they cannot issue. The upper panel shows the observed RMSE difference and the 95% percentile interval from resampling whole orbits. The lower panel shows all-calendar MSE bounds assuming one shared speed in [125, 1000] km/s for each unmeasured target. These panels use different units and answer different questions. The bounds quantify uncertainty due to missing targets. Only one unmeasured Solar Orbiter target and 51 unmeasured PSP targets have different policy predictions.
