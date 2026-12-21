# What would you check first?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Suppose a catalog kept the minute of each forecast but lost the seconds. To verify whether two later forecasts did better, which original records would you try to recover? A second exercise hides the observations instead. Each time, each candidate ordering must use only the information available in its own masked view.

This is a retrospective audit of the forecast archive. It scores a priority rule by the number of queries needed to establish both signs of the historical loss differences. The predictions are fixed. No distribution on missing values, prices of real records or estimates of future skill enter this calculation.

## Run one example

Run from the source root with Python 3.11. All inputs are included. The stand-alone priority script can be copied to a separate directory with just `masked.json`. Use fresh output names.

```sh
python -IBS experiments/inspection/submit.py --name time_total/2026/23 --export --out masked.json
python -IBS experiments/inspection/example.py --view masked.json --out order.json
python -IBS experiments/inspection/budget.py --view masked.json --out floor.json
python -IBS experiments/inspection/submit.py --name time_total/2026/23 --score order.json --out stop.json
```

The last command should give `('-', '-') 124 of 192 active`. Both differences favor the later issue. One step earlier the Kp numerator ranges from −99 to +3. After the next query its upper endpoint is −1. Divide by 6,552 for the difference in Kp MAE. The Brier difference uses 2,730,000 as its denominator.

Run the entire comparison and the independent checks with one command.

```sh
python -IBS experiments/inspection/replay.py --out inspection-run
```

No download or model fitting is needed. Check `replay.json` for completion. The runner refuses to reuse an existing output directory.

## Choose a question

An ID is `view/period/pair`. The periods are `2023-25` and `2026` (January through September). The six pairs are `01`, `02`, `03`, `12`, `13` and `23`. Cycles 0–3 are scheduled 47.5, 35.5, 23.5 and 11.5 hours before the target UTC day. Compare decisions 30 seconds into each scheduled minute. The latest NCEI copy is eligible once both its printed time and modification time have passed or equal the decision time. These clocks do not prove delivery. Missing messages stay missing. A decision with no eligible input uses Kp 2 or a flare probability of 5%.

**Total** subtracts loss at the older decision from loss at the later decision. **Scheduled** subtracts the loss obtained at the later deadline when only reports through the older cycle are allowed. In the second comparison both sides use the same deadline, so late older reports are available to both. The measures are Kp MAE and daily flare Brier score. Signs are certified separately even when two rankings concern the same observation.

| View | Available | One inspection reveals | First and second differences |
|---|---|---|---|
| `time_total` | Forecasts, minutes, observations | One file's effective second | Kp and flare total |
| `time_scheduled` | Same | Same | Kp and flare scheduled |
| `kp_bin` | Forecasts and precise proxy times | One GFZ Kp third, 0 through 27 | Kp total and scheduled |
| `kp_day` | Same | All eight GFZ Kp bins in a UTC day | Kp total and scheduled |
| `flare` | Forecasts and precise proxy times | One day with or without a GOES X1+ peak | Flare total and scheduled |

One file can apply to more than one day and task. Its second is common to all those uses. Only the current slot's file can straddle the minute in these panels. This is checked on the numerical archive. A new archive may not have that property. For Kp by day, unknown bins can take any values in the full product of their ranges. No chronological or physical coherence is assumed beyond the specified constraints.

## Submit another priority

Replace `order(view)` in [example.py](example.py) or emit the same JSON. The input contains the panel name, two metric names and denominators, two fixed sums and `records`. Each row is `[key, low1, low2, high1, high2]` in additive integer units. A variable with equal endpoints contributes a known value. Add all endpoints and fixed sums to form the initial intervals. Return exactly `{"view": <digest>, "order": [<key>, ...]}`. Include every key of nonzero width on at least one objective once, and no other key. The digest is SHA-256 of the canonical JSON as shown in the example. The evaluator accepts data only and never runs submitted code.

Do not use any answers, other views, released query logs or reference scores to design the order for a masked view. Only pass the one exported file to the rule. The evaluator checks membership and the view identity. It cannot detect prior access to a public benchmark. The submitted order is fixed before queries. A separate adaptive baseline can use only its prefix of revealed answers. Its queries are stored.

## Read the results

- [Primary protocol](protocol.md) and `primary/panels.csv` cover all 60 cases. The initial endpoints, restored totals, number of active records and three minimum budgets use one row per case. `orders.csv` gives all four orders, marginal stopping times, joint stops and intervals before and after the last query. Empty prior intervals mean the initial view already fixes both rankings. `permutations.csv` summarizes 1,024 uniform orders per case with seeds and trace hashes.
- `primary/keys.json` and `witnesses.csv` give sufficient sets for the individual and joint minima. `timing.csv` repeats the timing calculation at each of the 60 possible integer seconds. At 59 seconds the minute itself resolves every file. Treat the comparisons as overlapping descriptions of one archive.
- [Secondary protocol](budgets.md), `lower.json` and `secondary/budgets.csv` give lower bounds before observing concealed values and the measured adaptive cost. `secondary/adaptive.json` records its queries. `audit.json` and `audit-budgets.json` report independent reconstruction and optimality checks.

| January–September 2026, cycles 2 and 3 | Records / active | Bound before inspection | Minimum given answers | Fixed | Adaptive | Calendar | Random mean |
|---|---:|---:|---:|---:|---:|---:|---:|
| File seconds, total | 532 / 192 | 18 | 51 | 124 | 88 | 186 | 175.68 |
| File seconds, scheduled | 267 / 66 | 6 | 9 | 21 | 16 | 44 | 45.50 |
| Kp bin | 2,184 / 211 | 48 | 101 | 168 | 168 | 192 | 193.71 |
| Kp day | 273 / 44 | 10 | 27 | 33 | 33 | 40 | 40.10 |
| Flare day | 273 / 41 | 9 | 21 | 27 | 27 | 33 | 34.27 |

Fixed means decreasing sum of widths divided by their respective initial widths. This minimizes the remaining sum of normalized widths at every fixed budget by sorting. A different order can certify signs sooner. Across the 60 cases the fixed rule uses fewer queries than the random mean in 56, the same in two, and more in two. The adaptive rule drops a resolved objective and uses only the other width. It saves queries over the fixed rule in 30 cases, ties in 27 and uses up to two additional queries in three. No unit conversion between files, bins and days is assumed.

## Why the numbers are checkable

For each coordinate the least and greatest possible sums are attainable. In a clock panel each record contributes zero or one signed vector. For one verification value, the difference of two absolute errors is monotone in that value. A Brier difference is affine. Summing extrema within a day is valid because different bins can vary separately. An interval fixes its sign when strictly positive, strictly negative, or exactly zero at both ends. A failure on either coordinate supplies a completion that changes at least one of the two signs. No simultaneous attainment of the two coordinatewise endpoints is required.

Given all answers, let the full sum in one coordinate be `S`. A hidden answer `z` with endpoints `l,h` can move this sum toward or across zero by `z-l` for positive `S` and `h-z` for negative `S`. A strict sign survives exactly when the sum of these changes is at most `abs(S)-1`. At zero every term of positive width must be revealed. [proof.py](proof.py) maximizes the number of records left hidden under both constraints. It enumerates nondominated cost pairs at each cardinality for mixed records. For a fixed mixed set, records charging only one objective admit independent cheapest-first choices. The complement gives a shortest proof. Large arbitrary populations can make the frontier expensive. These finite instances require no approximate optimization.

[reconstruct.py](reconstruct.py) rebuilds decisions from separate numerical Kp and flare tables. It enumerates the 28 possible Kp outcomes and checks both clocks at each slot. [audit.py](audit.py) cross-checks all 2,880 NCEI values from the [earlier sweep](../../updates/vintages/precision.md). [bound.py](bound.py) asks if one fewer inspection could work. It bounds the gains from any set of that size by the largest weighted sums, then branches over counts of equal first gain when a convex bound is inconclusive. The same check verifies feasibility at the reported minimum. [check_budget.py](check_budget.py) checks the weighted inequalities by direct enumeration of either time setting and replays every adaptive choice. The tests include exhaustive small populations, adversarial requests and changes to the masked values.

## Relation to earlier work

[Stochastic score classification](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.ESA.2018.36) and [nonadaptive ordering](https://arxiv.org/abs/2111.05687) study query costs under probability models. [Active testing](https://proceedings.mlr.press/v139/kossen21a.html) seeks efficient risk estimates. [Kuboyama](https://arxiv.org/abs/2609.18622) gives exact stopping with partial labels, certificate sizes and a lower bound from potential gains for selective classifiers. Our marginal lower bound applies the same principle. The shared-budget version increases it on 30 of 60 cases. Requiring one consistent clock answer increases it again on 12 of the 24 timing cases. Both the marginal and joint versions rule out inspecting just one fifth of the active records on the same 32 cases. The bound can remain far below the minimum with actual answers. The application here tests simultaneous historical loss differences, including a file whose hidden time can affect two different tasks.

For the archive, clock conventions and attribution see [the source record](../../../docs/UPDATE-SOURCES.md). Credit NOAA SWPC, NCEI, Iowa Environmental Mesonet and GFZ Helmholtz Centre for Geosciences, [GFZ Kp data](https://doi.org/10.5880/Kp.0001) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Code uses the [MIT license](../../../LICENSE).
