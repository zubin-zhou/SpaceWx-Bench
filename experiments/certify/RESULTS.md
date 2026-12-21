# How much does a shared bulletin matter?

[Matched backup test and extensions](options/README.md) · [Same-window Top-K](rosters/README.md) · [Later-window replay](replay/README.md) · Same intact probabilities and different backup rules permit either service to win on utility. Across 24 warning settings, 10 reduce both shortlists and 3 also pass the repeated-margin criterion. The tables below retain the original roster.

On the two Kp calendars, separate service extrema certify 8 of 30 strict detection orderings. Charging event damage once per intersecting outage block certifies all 17 strict orderings found by exact replay. The [segment comparison](shared/README.md) also recovers the minimum margins. With 48 hours of false coverage valued as one hit, sharing the outage reduces the retrospective candidate count from three to two in 2025 and five to two in 2026.

The table below describes the base evaluator. Its **basic** column combines the service, local, file and applicable lead bounds. It excludes the [span and segment controls](shared/method_summary.csv). The exact column reports the attainable minimum on a shared list.

| Schedule | Files / cap | Units | Strict pairs, separate → basic → exact | Retained, basic → exact |
|---|---:|---:|---:|---:|
| KP 2025 | 662 / 33 | 64 episodes | 2 → 2 → 8 of 15 | 4 → 4 |
| KP 2026 | 542 / 27 | 40 episodes | 6 → 6 → 9 of 15 | 4 → 2 |
| D5 2025 | 661 / 33 | 13 positive days | 0 → 0 → 0 of 6 | 4 → 4 |
| D5 2026 | 545 / 27 | 9 positive days | 0 → 0 → 0 of 6 | 4 → 4 |
| D6 | 981 / 49 | 2,943 issue–lead cases | 0 → 5 → 5 of 6 | 1 → 1 |

See [pairs](tables/pairs.csv), [candidates](tables/candidates.csv) and [overview](tables/overview.csv). Studies use different scores and overlapping archives. Pair counts are descriptive. Each period is an evaluation window, not a full-year sample. Ties never eliminate a service. A service remains if no fixed rival strictly dominates it for every legal list. This does not ensure that a single list makes it the winner against all rivals.

* **KP.** In 2025, Base (fallback), Linear, MLP and Residual remain. Maximum regret is the largest number of additional hits any rival could get on the same list, including zero against oneself. The smallest maximum regret is five hits, shared by Base, MLP and Residual. In 2026, Residual rules out Tree and MLP by at least three and two hits. Hinge stays because its best result against Residual is a tie. Residual has zero maximum regret. The two windows use validation thresholds frozen on 2024.
* **D5.** MLP leads Latest by one day in 2025. One missing file can erase that lead and three can reverse it. In 2026 the intact comparison ties. [First crossings and dates](tables/daily.csv) distinguish a lost detection from a net loss. [Per-service losses](../warnings/cost/tables/first.csv) separate zero intact hits from losing all original hits.
* **D6.** Minimizing each lead independently already confirms five pairs. Exact optimization increases the Trend over Midpoint lower bound from 0.22596 to 0.25008 sfu. Midpoint can trail Bulletin by 0.00017 sfu. Its sign change has very small magnitude.

## Which warning counts?

The following entries are **minimum hit differences**, with Residual first, at a 5% validation allowance. The continuous rule counts adjacent Kp ≥ 5 bins. Quiet24 joins episodes until eight quiet three-hour bins intervene. First credits only the first target. Any credits a qualifying alert for any bin with at least 12 hours of notice before onset. Neither grouping identifies independent physical storms.

| Event definition | Tree 2025 | Tree 2026 | Linear 2025 | Linear 2026 |
|---|---:|---:|---:|---:|
| Continuous, any | +4 | +3 | −1 | +4 |
| Continuous, first | −3 | +2 | −2 | +3 |
| Quiet24, any | +1 | −1 | −1 | +1 |
| Quiet24, first | −1 | −1 | +1 | +1 |

Residual's default advantage over Tree survives each individual quiet-group omission (32 and 27 checks), yet fails to persist across these definitions. The 2025 reversal against Linear survives 30 of 32 omissions. Removing the group starting 5 April or 29 September yields a tie. Only scoring changes during omission. At 1% or 10% validation allowance, five candidates remain in 2026 rather than two. [Other rules](tables/sensitivity.csv) · [Group omissions](tables/omissions.csv) · [Strong episodes and changes](tables/events.csv). Peak is in thirds of Kp. Blank lead means no qualifying detection.

Under the default rule, Residual leads Linear by three intact detections in 2025. On a 19-file witness it trails by one while recording 126 fewer false hours. Count a negative three-hour target once if either lead alerts. For utility H + bS − F/48, H counts timely detections, S the subset reaching Kp ≥ 7, and F false hours. With b = 0, combining separate component bounds confirms 8 pairs across the two windows and joint optimization confirms 15. Here separate and best both denote the component bound. It differs from the per-service bound above. At b = 1, those counts are 4 and 8. These are illustrative costs. [Utility and false coverage](tables/utility.csv)

## How to check the guarantee

The empty list is legal. A common file can disappear once and affect several targets. Use at most floor(0.05 × files) missing files in up to two runs, separated at a time break even for adjacent indices. The step is 12 hours for KP and D5 and 24 hours for D6. Rank, hit set and false coverage may all change.

1. Orient intact score A ≥ B. For each list let the gap be A minus B. The separate bound subtracts the best score of B from the worst score of A. Local sums independently minimized unit gaps. Lead sums the three separately minimized D6 lead totals with the same cap and cuts.
2. For each unit and every nonempty local mask T, divide the positive drop in gap by the size of T. Each file in T takes its largest such share over masks. The sum of those shares on any realized mask covers that unit's loss. Add weights across units. Maximize covered damage by a dynamic program tracking position, missing count, run count and previous missing state. Subtract maximum damage from the intact gap and round the bound up to integer ticks. Weights use a common integer denominator. Best takes the maximum over applicable bounds.
3. Expand each local table into multilinear terms. Optimize the signed sum in both directions. A second implementation processes raw tables from right to left, keeping exactly the future bits needed for earlier terms and run continuity. It checks all 48 main pairs. The solvers share inputs. Direct score replay verifies attainability. Exhaustive checks cover 28 small configurations including breaks, shared alternatives and zero budgets.
4. A greedy search fixes the most damaging single run and adds a second if useful. It attains 900 of 930 Kp minima, misses by up to two hits, agrees at all 30 full caps and finds all eight reversals. First nonwins and losses agree wherever they occur. A feasible reversal is conclusive. Failure to find one cannot certify strict superiority. The budget points are nested. [Budgets](tables/budgets.csv) · [Crossings](tables/crossings.csv)

[Timing](tables/timing.csv) gives wall seconds in one run on an Intel Core i9-14900HX, Windows, Python 3.11.14, NumPy 2.2.6, one OpenBLAS thread. Input includes loading and building local tables. Compile builds score terms. Separate includes both service extrema. Relaxations include the local, file and applicable lead bounds. Joint covers both exact endpoints. Cross checks both by the second solver. Replay checks their scores. Shared initialization is charged to the first window. Peak process working set for the full reproduction including sensitivity was 91.5 MiB. Timings depend on hardware.

[Commands and input contract](README.md)
