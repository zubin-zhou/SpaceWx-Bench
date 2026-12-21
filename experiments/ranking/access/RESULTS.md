# What changes when the refresh is late?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

All dates were previously inspected. The [design](DESIGN.md) and [source lock](design.json) precede these calculations. This is a historical follow-up. Keep separate the observation file, the simulated failure to obtain a refresh, and the model score.

## Observation coverage

Among 18,475 midnight targets from 1975–2025, the previous day's disturbance flag coincides with a fresh wind gap on 1,347 of 2,710 flagged days (49.70%), against 35.04% otherwise. Compare within year, month and old wind gap status. Reweight unflagged days to the distribution of the 2,687 supported flagged days. The rates become 49.65% and 50.81%, a difference of −1.16 percentage points. The corresponding southward field comparison is −2.35 points on 765 of 771 flagged days. Both simultaneous bands include zero. There are 6,260 gap days out of 7,970 early targets and 611 out of 10,505 later ones. The marginal rates alone would give a misleading impression.

A particle environment can affect [spaceborne plasma measurements](https://doi.org/10.1002/2013SW001007). Our flags proxy earlier activity. They do not measure particle contamination, instrument state or telemetry. A missing Bz cannot trigger. Residual confounding and selection into observable histories remain. This analysis neither establishes random missingness nor identifies a missing-not-at-random mechanism.

## The cost of the same number of late updates

Take old Dst at or below −50 nT or observed GSM Bz at or below −10 nT, separately, at any of the 24 old hours. They end before the 24 new hours. Use the archived W forecast on other dates. The archive's original gaps remain. Fallback means using O for that decision alone. All losses below are Brier × 1,000 per scheduled midnight target.

| Loss relative to D | W intact | Flagged fallback | Uniform fallback | Flagged minus uniform | 95% one-year band | Two-year band |
|---|---:|---:|---:|---:|---:|---:|
| Dst, entry | −0.832 | −0.467 | −0.278 | −0.188 | [−0.486, 0.109] | [−0.505, 0.128] |
| Dst, presence | 6.893 | 12.548 | 11.115 | 1.433 | [0.146, 2.720] | [0.282, 2.584] |
| Bz, entry | −0.832 | −0.779 | −0.661 | −0.119 | [−0.221, −0.017] | [−0.210, −0.028] |
| Bz, presence | 6.893 | 8.334 | 8.152 | 0.182 | [−0.534, 0.897] | [−0.613, 0.976] |

The two signals have different budgets. A negative excess can mean a smaller penalty, even while fallback still hurts. Dst excess for presence is +0.456 in 1975–96 with bands spanning zero and +2.174 later with both bands positive. For Bz and entry neither era separately excludes zero under both block choices. Triggered loss preserves the pooled rankings. Conditioning on the **actual** fresh gap retrospectively instead of either pre-window flag changes entry from −0.832 to +0.052. That rule cannot be used to pick a stream beforehand.

With k flagged among n days in year y, the excess is the sum of (flag − k/n) times (loss of O − loss of W), divided after pooling by all scheduled days. It measures alignment with the cost of missing an update. Uniform k-subsets and uniform circular shifts have the same expected loss because each day appears with probability k/n. Shifts preserve cyclic runs, including wraparound. Shift minima and maxima allow a separate offset per year. Arbitrary k-subset bounds sort observed penalties within each year. Neither is a forecast. See [coverage](results/coverage.csv), [scenarios](results/mechanisms.csv) and [bands and year deletions](results/bands.csv).

## A network can score well and still contradict itself

The [temporal patch model](patch.py) borrows [time patches](https://arxiv.org/abs/2211.14730) but mixes channels inside patches. It has 11,844 parameters. It sees W only. The earlier attention model shares 13 views during fitting. The comparison fixes information at prediction, dates and outcomes. It does not equalize compute or the training objective. Each year trains from scratch for ten passes. There are no abstentions or test-driven choices. Point scores are RMSE and event scores below are Brier × 1,000.

| 2022–25, 11,592 targets | Dst | Kp | Entry | Presence | Order violations |
|---|---:|---:|---:|---:|---:|
| Tree | 20.442 | 1.282 | 61.921 | 78.796 | 2,481 |
| Linear | 20.500 | 1.309 | 62.912 | 81.488 | 3,206 |
| Channel attention | 20.504 | 1.288 | 62.177 | 81.400 | 3,546 |
| Patch mean | 20.399 | 1.284 | 61.364 | 75.644 | 5,780 |

Presence improves against each reference under both block lengths. Relative to the tree the other three contrasts span zero. Against linear, Kp improves under both blocks and entry under 56 days alone. No other contrast excludes zero. Seed 37 alone loses to the tree on presence. [All seeds and years](results/scores.csv) · [All contrasts](results/paired.csv)

Entry implies presence. After seeing the violations, we applied the existing [order diagnostic](../../updates/refresh/diagnostics.md) to the new output and checked the three existing references on these years. Average the two probabilities only where out of order. For the patch mean this changes entry by +0.147 and presence by −0.219. The sum cannot increase under Euclidean projection, yet one component worsens. The projected presence scores for tree and patch are 78.790 and 75.424. [Original scores remain primary](results/nesting.csv).

Bands use 10,000 paired bootstrap draws and the 95th percentile of the maximum absolute standardized deviation. The annual analyses resample nonoverlapping one- or two-year groups, keeping the last short group, with six contrasts per period. Model bands resample 28- or 56-day groups within each of four fixed years, keeping partial groups, with twelve contrasts. Recompute denominators in every draw. Bands address within-family sensitivity, without correction across exploratory periods, training randomness or earlier studies. They cannot establish universal or prospective superiority.
