# How much does one set of orbits determine the ordering?

At midnight, a relaxed autoregression (R) beats its strict counterpart (S) with 400 km/s as the shared backup. With the last scheduled speed as backup, S wins. The original comparison gave each of six Solar Orbiter orbits the same weight. Two of those orbits never distinguish the services. We asked how changing the weights and allowing for missing speeds affect **the same two signs together**.

| Six draws from the six Solar Orbiter orbits | R wins, then S | Other definite pair | At least one tie or unresolved winner |
|---|---:|---:|---:|
| Measured dates | 41,390 (88.7%) | 5,202 (11.1%) | 64 (0.1%) |
| All dates, for every permitted speed | 30,406 (65.2%) | 3,643 (7.8%) | 12,607 (27.0%) |

Every row counts the 46,656 equally weighted ordered draws with replacement, using the same draws under both policies. Percentages are rounded. On the second row, every other definite pair favors S twice. Unresolved does not mean reversed. These are exact frequencies for a specified change in the orbit mix. The six orbits remain the entire sample. **No confidence level for a future orbit follows.**

Starting from equal weights, the smallest amount of weight that can erase a guaranteed reversal is **6.52 percentage points**. Move it from `solo_20231007` to `solo_20250916`. Under 400 km/s the largest possible signed MSE gap rises from −76.36 to the boundary of strict preference. On measured dates alone at least 16.40 points must move. Dropping one orbit and redistributing its weight uniformly moves 16.67 points, but the destination matters.

On the original PSP midnight test, R wins twice on measured dates in 98.7% of draws. Both winners are unresolved on the whole schedule in **every** draw. We retained the pooled hourly analyses and the different-model pair as controls. All eight settings and checks · [Design recorded after the original per-orbit results](design.md)

## Calculation

Use the signed differences of **mean squared errors** within each orbit. Their weighted sum has the same sign as the difference of the two pooled RMSEs. Averaging signed RMSE gaps can give a different answer. Measured dates divide by the measured count on that orbit. Scheduled dates divide by the full orbit count and let each unknown take any speed in [125, 1000] km/s.

* Each policy's weighted endpoints are exact because the unknowns on separate orbits are disjoint. A guaranteed ordering must hold for every permitted assignment under both policies. The two adverse endpoints need not be reached by the same assignment. Testing whether some assignment can realize a pair is a different [joint feasibility question](../README.md).
* For G groups, enumerate the integer count vectors summing to G. A vector with counts `c_i` represents `G! / product(c_i!)` ordered draws. We use 462 vectors for Solar Orbiter and 352,716 for PSP. Integer totals, first and second moments are checked. Exact rational arithmetic resolves signs near the threshold. The six-orbit results also pass an independent enumeration of all ordered draws.
* For each guaranteed winner, take the lower bound on its advantage per orbit. Move weight from the highest such value to the lowest, then continue in descending order. Each unit moved gives the largest possible reduction, until the average advantage reaches the threshold of 1e−9 (km/s)². A separate linear program minimizes half the L1 change subject to the same boundary and simplex. The smaller distance across policies is the distance to losing at least one sign.

## Reproduce

Use the [locked CPU environment](../../../support/reproduce/VERIFY.md) and the `transfer` directory from that replay. Alternatively download just groups.csv and scores.csv as raw files to the input directory. This follow-up requires no new observations. Its checksum gate accepts the two verified platform outputs. Use the published inputs if another environment differs.

```sh
python -B experiments/time-transfer/orbit-mix/check.py
python -B experiments/time-transfer/orbit-mix/run.py --input .replay/audit/transfer --out .replay/orbits
```

The optional `--reference` accepts the published summary. Run in a fresh output directory. The script checks every uniform comparison and every single-orbit deletion against the source tables.
