# Does screening on a past year improve a later decision?

The full 11-service KP experiment finds no incremental roster benefit over sorting by intact utility at the same K. Both rules selected the same members at both annual origins. In a nested six-service experiment the shared list reduces the first window's worst loss from 54 to zero relative to the intact list, ties the individual-floor list and ties all controls on the second window. The [fixed design](DECISION.md) stops here.

## Two historical selections

Use the archived predictions, 2024 joint 5% negative calibration, any timely hit on continuous positive episodes and at most two runs within 5% of files. U = 48H − F in equivalent false-alert hours. This is a hypothetical tradeoff. The model pool stays fixed within each comparison. Upstream forecasts can change by year.

- [2025 selection](out/lock2025.json) uses 2024, also used for model and threshold selection. [2026 selection](out/lock2026.json) uses the full 2025 evaluation window. The annual Kp files have January 8 modification dates in the following years. Source labels agree with the selection archives. At each February 1 cutoff the earliest test issue is on or after the cutoff. The first 48 h target follows on February 3. January 2026 is excluded. These dates define a retrospective simulation on previously inspected data.
- Retain every service with no guaranteed loss to another under a common mask. Let K be the size of this set. Compare with the same K by intact U, highest individual minimum U, and count of strict wins from independent extrema. Break ties by intact U then fixed service index. A full list cannot filter. The [table](out/rosters.csv) records each list and the highest source-intact member chosen within it.
- Loss is the difference between the best U in the whole pool and the best U on the list evaluated on the same target mask. The maximum over masks assumes the best member can be identified after the fact. The fixed-member check removes this freedom. Lower loss is better.

| Target | Pool | K | Shared worst | Intact top K | Individual floors | Independent wins | Fixed member from shared list |
|---|---:|---:|---:|---:|---:|---:|---:|
| Feb–Dec 2025 | 11 | 7 | 0 | 0 | 0 | 0 | 186 |
| Feb–Sep 2026 | 11 | 4 | 195 | 195 | 195 | 195 | 357 |
| Feb–Dec 2025 | 6 | 5 | 0 | 54 | 0 | 54 | 432 |
| Feb–Sep 2026 | 6 | 4 | 123 | 123 | 123 | 123 | 261 |

In 2026 the shared list contains mlp, residual, tab and text. With intact inputs its loss is 57. Deleting three unmatched NOAA slots in the window gives 51. The worst mask (indices 186–202 and 296–302) lets multi beat tab by two hits and 99 fewer false hours, giving 195. Historical mismatches are archive proxies, outside the two-run constraint in 2025. The fixed choice in both 11-service lists is text. No strategy has evidence for prospective deployment gain.

Subwindows 02, 05, 08 and 10 begin in February, May, August and October where present. Each keeps the annual decision, recomputes observed episode boundaries and applies the file cap locally to the linked calendar. The same boundary file can appear across windows. These are sensitivity checks on a different time horizon. Compared with the individual-floor list the shared list wins once, ties twice and loses four times in these seven blocks. The pooled annual loss need not dominate any one block's loss. Subwindow results cannot be added or treated as independent annual tests.

## Recovery policy

Keep the thresholds fixed. If the first eligible input is lost, use the next available version and eventually Base (chain), or go straight to Base (direct). Choose direct separately per service only when it strictly improves the source-year minimum U. This leaves intact scores unchanged. The [paired replay](out/backup.csv) gives both floors, direct minus chain on common masks, endpoint indices, and archive scores.

The 2024 rule switches linear, hinge, tree, mlp and invert in 2025. Four floors tie, tree drops from −27 to −42, and each paired interval crosses zero. The 2025 rule switches none in 2026. A zero difference in floors need not mean identical behavior. Across 20 switched service-block cases, three floors improve, eleven tie and six decline. No additional policy search followed.

## Audit and cost

[Calendar](out/calendar.csv) maps file IDs by target year and block. The solver enumerates every feasible zero-, one- and two-run list via exact local increments. A separate count DP verifies 94,797,086 and 27,873,721 masks in the full windows. [Audit](audit.py) checks score differences by reverse local-table DP, replays witnesses and uses a joint vector DP for the 19 distinct challenger problems where independent pairwise upper bounds leave room for a worse loss. Matched prior intervals come from the [11-service matrix](../matrix/out/pairs.csv) and [six-service matched window](../transfer/out/hist_pairs.csv).

[Method costs](out/efficiency.csv) and [isolated processes](out/isolated.csv) and [a second run](out/isolated_repeat.csv) use the original full 2025 and 2026 stability windows, including January 2026, separately from the February decision tests. Per window, measure all 55 pairs, two directions. Independent, span and segment produce bounds. Greedy and stratified sampling provide candidates. Blank entries indicate inapplicable metrics or unavailable timings. Errors are absolute differences from exact endpoints. At two runs segment matches all H endpoints and 219/220 U endpoints. Greedy misses one H and three U reversals. For H, 10,000 sampled masks miss 12.8 reversals on average across 20 seeds.

Archived times are solver-only measurements from the stability study. The efficiency table uses the first execution. Both executions of the two-run test split methods across processes and reuse the prepared task. They include increment compilation for DP and greedy. Sampling reuses compiled increments. Peak working set covers the entire process including input and reference tables, accumulated across measurements. Speed and memory are implementation-specific. No algorithm has a uniform advantage on these metrics.

## Reproduce

Use the complete checkout, Python 3.11 x64 and [pinned wheels](requirements.txt). For the numerical rebuild use a Windows x64 MSVC shell. Use fresh output folders.

~~~sh
python -m pip install --require-hashes -r experiments/unified/decision/requirements.txt
python experiments/unified/decision/run_all.py . decision-run
python experiments/unified/decision/clean.py . compare-run
python experiments/unified/stability/check_lists.py .
~~~

The kit check verifies hashes, recomputes 48 pairs, replays 96 endpoints and submits a deterministic example forecast using only the exported KP features. It is an automated integration check. The full rebuild uses archived option probabilities, with no model refit, network or new labels. See [source limitations](../../../SOURCES.md) and [training prerequisites](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/reliability/README.md). No receipt-time records are inferred.
