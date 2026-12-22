# Reproduce the figures

From the repository root, run the checks with Python 3.11. Drawing the figures also requires Matplotlib. Both drawing commands below write into the same output directory.

~~~sh
python analysis/tradeoffs/check.py
python analysis/tradeoffs/figures.py ../redrawn
python analysis/tradeoffs/curves.py ../redrawn
~~~

- **Figures 1 and 2** show how repeat hits affect the number of storms warned and how a single file can support two alerts. The schematic shows the time of the source bulletin and both target times in UTC. Its layout differs from the typeset overview.
- **Figure 3** reads the fixed and expanded groups from [summary.csv](../roster/summary.csv). Each row uses the two leaders in that group. Divide the gap in their scores by the gain detectable at 80% power for that pair. The markers overlap where both groups give the same ratio. Use 28-day blocks except for D3, which uses whole orbits.
- **Figure 4** uses the same resampling units in [interaction.csv](../history/data/interaction.csv). Each task has its own scale. The half-ranges for D1 through D7 are 0.25, 1, 8, 14, 4, 3 and 2 in row units. Use the numbers to compare effect sizes.
- **Figure 5** pools the two test windows in [grid.csv](grid.csv) at each of 231 validation allowances. The markers use 127 quiet targets on validation. For the bottom row, retain all points with at most 1,089 false hours on test and take the largest storm count for each service. This comparison uses test outcomes and cannot set a deployment threshold.

The drawing commands reproduce the data displays in the [paper](../../paper/SpaceWx-Bench-KDD-2027-preview.pdf) offline. Without an output argument, curves.py saves events.pdf beside the script.

The checks aggregate stored predictions and scores. They do not train models, download observations or recover provider files. See analysis/decisions for the underlying ridge replay. All comparisons use the same two historical windows.

- grid.csv gives annual counts of storms warned at least 12 hours ahead (H), false hours (F) and storms warned 48 hours ahead (H48). B and R denote Bulletin and History. No prefix means ridge. Each cap counts distinct quiet targets on the 2024 validation set. The two leads alternate, starting at 24 hours. The main cap is 127. Time-based hashes break ties.
- events.csv gives hours of notice per storm at 127, with zero for a miss. Manual context labels use the NOAA weekly reports linked in each row. We matched the UTC onset day to the conditions described for that day, using the stated transition time when available. H means a coronal hole or high-speed stream, C a reported CME influence, M mixed or possibly embedded transients, U unclear. These are retrospective associations. The two events in October 2025 attributed to possible CMEs on 18 and 19 October illustrate uncertainty in the reports.
- frontier.csv compares the highest observed H for each service at every three-hour upper limit within the overlapping F range. Win, tie and defeat count limits where History covers more, the same or fewer storms. These correlated comparisons describe the observed curves. No threshold was chosen for deployment using test results.
- leak.csv gives sums of squared errors, calls, H and F for the two fixed ridge services. Legal uses the deadline. Common takes the final edition only on calls with a legal outlook. Last also replaces 630 fallbacks. Both diagnostics retain original lead labels for counting nominal hits even when later data invalidate the forecast.
- intervals.csv uses 3,000 paired resamples of circular 27-day blocks within years. Invalid denotes the last-edition diagnostic. Intervals are pointwise.
- discrimination.csv records within-task Holm results for the original groups. Excluding D6 gives a sensitivity check on the six remaining tasks. The final columns additionally show the sensitivity to removing only the D6 LightGBM and CatBoost entries, before and after recomputing Holm.

## Trace individual warnings

Run **python analysis/tradeoffs/allocation.py** with standard Python. It reconciles timely intervals with first hits and repeats. In allocation.csv, B uses the outlook and R adds measurement history. Each row records an onset in UTC, the best timely notice in hours (zero for no timely alert) and the number of timely intervals after merging leads. In burden.csv, flagged quiet targets equal flag24 + flag48 minus both. Each costs three false hours.

The first four comparisons share 104 storms. Fixed, Cutoffs and Refit use the same subset of 39, with both deadlines from 9 January 2026. Cutoffs keeps the original ridge models and resets alert thresholds on February–November 2025. Refit trains through 2024 and calibrates on those same 2025 dates. All three use the original annual fallback stream. These rows support a recount. They contain no raw observations or model weights.
