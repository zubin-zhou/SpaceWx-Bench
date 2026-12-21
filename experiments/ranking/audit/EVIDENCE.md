# What the reported numbers mean

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

## Frozen calendars

* D6 uses 1,004 targets at each of 21, 45 and 69 h from 1 January 2024 through 30 September 2026. At 23 UTC on each of 1,006 distinct decision dates use the current eligible RSGA. There are 983 usable pairs per lead. Without a pair both arms revert to the latest qualifying observation in seven days, then 100 sfu. H fits level and history. P adds earlier guidance for this target. G and Q fix the coefficient on the current reading to one. Earlier guidance is unavailable for 69 h, leaving ten paired contrasts. Direct guidance and the midpoint against persistence each have three contrasts. Keep annual fits fixed.
* D4/D5 compare adding versus withholding the 12:30 nominal issue at 12:35 UTC the preceding day. Select among four slots. Keep the last eligible issue or revert to Kp 2 and probability 0.05. Both conditional predictions are recomputed. A single file can affect eight Kp bins and the X1+ daily peak proxy for R3+. Keep 1,096 and 273 days in separate 2023–25 and January–September 2026 panels. IEM and NCEI are two records of related products. Do not pool them as independent replications.

Every old decision cutoff and edition remains in force. The earlier results and target periods were known. See the [initial scope](DESIGN.md), [size question](FOLLOWUP.md), [verification and time sensitivity](SENSITIVITY.md) and [omission diagnostic](OMISSIONS.md). All three follow-ups were added after earlier results were examined.

## Cost versus attainable size

Let S be one column's original signed sum of losses with the field minus losses without. Each timing state contributes an integer vector at one decision. Sum the entries of a column under a common timing choice to obtain T. For a nonzero S require sign(S) times T to be strictly below −r times |S|. A tie fails at r = 0. At r = 0.5 the opposite gap must exceed half the original size. Multiplying by two makes the test integral. S can have either sign. The test never adds Kp error and Brier loss.

| Panel | Largest separate cost | Shared cost | Shortest full-cap run in days | Weakest separate maximum | Best shared minimum |
| --- | ---: | ---: | ---: | ---: | ---: |
| D6 direct | 62 | 129 | 944 | 207.82% | 96.26% |
| D6 midpoint | 123 | 164 | 998 | 105.61% | 76.17% |
| D6 ten regressions | 209 | 230 | impossible | 55.75% | 43.1268–43.1338% |
| IEM 2023–25 | 3 | 4 | 146 | 213.73% | 213.73% |
| NCEI 2023–25 | 3 | 6 | 228 | 150.51% | 150.51% |
| IEM 2026 through September | 6 | 7 | 163 | 38.94% | 38.94% |
| NCEI 2026 through September | 6 | 7 | 164 | 38.94% | 38.94% |

The first three numeric columns concern strict sign changes. File counts have no date-contiguity constraint. The last two columns instead remove the count budget and compare the largest possible reverse gap as a share of the original. Each entry uses its own original magnitude. The D6 cap is 3,542 s. The bulletin cap is three hours. All seven full-calendar examples resist a common delay, including ties at the all-fallback state. The table is a reading aid. The four regression subfamilies and every cap and threshold appear in the output files.

### Why the shared upper limit is credible

For each column orient the loss difference toward reversal. Divide by its original magnitude for a relative gap, or by the fixed loss divisor for sfu. Take the minimum over columns, then maximize over shared histories. A list of delayed files gives a lower bound. For an upper bound, the minimum of normalized values cannot exceed a weighted average with nonnegative weights. In integer units maximize the weighted numerator independently at each decision, sum those maxima and divide by the weighted sum of the divisors. A single set of weights rules out all larger values. Finite grids allow tighter bounds. The checker enumerates the nine-file panels and can round a strict improvement to the next possible loss on each lattice.

For D6 at 3,542 s the weakest separate absolute maximum is 0.62136 sfu. A common history achieves at least 0.487140 sfu in every column and no history exceeds 0.487411 sfu in every column. The relative and absolute optimizers need not select the same reports. In the earlier study requiring each opposite gap to exceed 0.10 sfu needed 263 files, up from 230 for a sign change. The narrowest reversed gap in the 230-file example is just 0.00043 sfu.

### Checks that did not distinguish the methods

Across all 75 overlapping panel and threshold settings, allowing late backups, allowing only late current issues and zeroing all affected date differences gave equal joint minima or the same impossibility. This equality is empirical. In NCEI an older file that misses on 14 May 2024 changes both losses on a previously tied date. Zeroing the date cannot reproduce that local effect. For the four D4/D5 panels the shared budget is higher than the hardest single budget, yet the largest shared relative size equals the weakest separate maximum.

Of the 75 settings, 31 fail even separately, eight fail only jointly and 36 are feasible jointly. Of those 36, 17 admit a single full-cap interruption. A common delay works in zero settings. Six D6 contrasts and the ten regression contrasts are reused at several caps. These counts are **not** rates over independent experiments.

## Historical versus statistical conclusions

At the 3,542 s cap the H sum argument persists under all 8,192 combinations of the recorded verification values on 13 disputed dates. Keep one value per target even when it is used by several decision dates. This does not include unarchived versions.

With DSD held fixed, 38 of 39 one-block omissions at 28 days and 17 of 20 at 56 days retain the ten-way half-gap conflict. Removing 12 August–8 September 2024 allows a joint reversal at 28 days. Removing 12 August–6 October or 7 October–1 December 2024 does so at 56 days. Omitting 1 January–25 February 2025 at 56 days instead makes one component individually unable to cross half. Under the earlier two-block December convention 39 of 40 omissions retain the conflict.

The elementary H inequality is sufficient. Its failure alone proves nothing about joint feasibility. The omission numbers use separate feasible histories or bounds for all retained sets. Common reweighting by decision-day blocks gives wide simultaneous bands crossing zero for the H sum deficit and five of the separate half-gap margins. This precludes a claim that the same numerical separation must recur. Delay budgets use realized errors, with no probabilistic model of reporting faults or causal interpretation. No forecast should be withheld on the basis of these diagnostics.
