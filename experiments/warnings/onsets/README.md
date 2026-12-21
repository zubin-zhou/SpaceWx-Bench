# Are more onsets detected early at the same false alert burden?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

The [design](DESIGN.md) fixes the contrasts and explains why the rolling comparisons complement the [D2 scores](../../linked/RESULTS.md). These are retrospective operating points, chosen by a rule that reads the full test outcomes. Year-ahead thresholds cannot be inferred from them. All forecasts were sealed before this diagnostic. The 6–30 h target is open at its upper boundary.

## Reproduce the comparisons offline

Use the Python 3.11 and NumPy 2.2.6 environment in [the linked study](../../linked/README.md). Run from this directory with assertions enabled.

~~~sh
python -B replay.py
python -B check.py
~~~

The first program checks all count identities and reconstructs [the intervals](summary/bands.csv). The second uses an independent calculation of the spread, maximum and critical value and checks the printed values. The release has no hourly data, individual forecasts or event identifiers. Follow the [attribution and access rules](../../linked/CREDIT.md).

## What is counted

Both four-year periods have 11,588 fully verified rolling origins and 103 distinct reachable new onsets after a quiet day. Mark an origin as negative if no qualifying onset occurs in its window. For each forecast, take the longest descending score prefix with at most the stipulated number of negative origins. At 5% this gives exactly 538 false alerts in each period. A hit is the first alert for an onset. A longer minimum warning time keeps **all** 103 onsets in the denominator. Median hours condition on hits and can change when different events are detected.

| Period | Service | Hits ≥6 h | Hits ≥18 h | Median hours among hits |
|---|---|---:|---:|---:|
| 1993–96 | TCN, summaries | 32 | 11 | 11.5 |
|  | TCN, full history plus summaries | 33 | 12 | 11 |
|  | Tree, summaries | 36 | 18 | 17.5 |
|  | Tree, full history plus summaries | 37 | 18 | 16 |
| 2022–25 | TCN, summaries | 41 | 13 | 14 |
|  | TCN, full history plus summaries | 45 | 15 | 15 |
|  | Tree, summaries | 52 | 25 | 16.5 |
|  | Tree, full history plus summaries | 45 | 17 | 16 |

The TCN gains four onsets and loses three early, then gains nine and loses five in the recent period. In that period the tree loses seven on net. All 240 paired differences in detection fraction have simultaneous intervals spanning zero at both block lengths. The intervals are wide. This does not establish equality. A benefit for detecting a disturbance already in progress does not establish earlier warning.

## Read the data

- [alerts.csv](summary/alerts.csv) gives raw counts and first-lead medians. [leads.csv](summary/leads.csv) gives histograms of the earliest lead among distinct hits. [pairs.csv](summary/pairs.csv) gives common, added, lost and missed events. Zero-based omit indices 0 to 3 remove one year of the period and set new empirical cutoffs. Use −1 for all years. The tie order is earlier issue first, with later first as a sensitivity check. No warning threshold was fitted for future use.
- [draws.npz](summary/draws.npz) contains 10,001 aggregate count rows for each span and period. Row zero is the estimate. The others are paired block draws. Keys n and h index total onsets and detected onsets. For example h1_28 is the later period with 28-day blocks. The last three dimensions are service order as in [replay.py](replay.py), budgets of 1, 5 and 10%, and minimum leads of 6, 12, 18 and 24 h. No individual storm is given a release identifier.
- For the earliest qualifying hit at a specified lead, keep each event's best probability rank among eligible origins. Count earlier negative origins by calendar block. A dot product with resampled block multiplicities gives the negative count ahead of the hit. Recomputing the permitted count for the new sample and comparing these integers resets the cutoff in each draw. A missed opportunity contributes zero. Each onset moves with all of its opportunities and receives its own multiplicity. Short calendar blocks at year-end are retained even if no negative origins remain.
- The [bands](summary/bands.csv) give unscaled fractions. The simultaneous family applies separately to each span and the default tie order. It covers the ten indicated paired contrasts, including the simple exclusion diagnostic Q, across both periods, three budgets and four minimum leads. No band is claimed for medians or all possible service pairs. Cluster resampling, the fixed periods and post hoc design limit inference.

## Rebuild from the source

Use the [training steps](../../linked/TRAIN.md) first. Supply the original annual files in `raw`, sealed forecast files in `fits` and `extra`, and their associated `aggregate` and `extra-blocks` directories. The released sealed-file receipts can only be used with matching private files. A refit must use its own receipts. These paths are arguments, not additional downloads.

~~~sh
python -B ranking.py raw fits aggregate extra extra-blocks rebuilt
python -B second.py raw fits aggregate extra extra-blocks rebuilt
python -B replay.py --input rebuilt --write rebuilt/bands.csv
~~~

The independent grader reads the hourly observations, ranks negative origins directly and checks all 720 combinations of period, ties, omissions, budget and model. It checks 2,400 matched comparisons and 4,032 detection counts on explicit draws including unperturbed samples. Tiny changes to probabilities on a new refit can reorder alerts. The fixed numerical checks apply to this release.
