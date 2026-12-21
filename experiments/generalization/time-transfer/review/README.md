# Which missing verification is worth checking?

Suppose a curator can recover one exact speed from an archive. The forecasts are already fixed. Can we choose a time without seeing the observation? Does that help identify the best service?

[Design recorded before selecting hours](../review-design.md) · Aggregate results · [Use your forecasts](../../../support/reproduce/CALENDAR.md#prioritize-missing-verifications)

A [follow-up study](../../../ranking/review-intervals/README.md) uses observed errors outside each window to target winner decisions directly. It tests the same D3 outages, transfers the method to D1 and D2 and checks structural impossibility on genuine gaps.

## An exact rule for one objective

With two completed predictions `a` and `b` for a single target of weight `w`, the MSE difference depends linearly on the verification. On an assumed interval [L,U] the attainable gap has width `2 (U−L) w |a−b|`. Revealing the actual value removes this entire width, whatever the value. For unrestricted absolute error the width is `2 w |a−b|`. Apply this to **all pairs of services within each fallback rule**, with each pair and each rule equally important. The objective sums the widths of these separate ranges. It does not measure the volume of their joint feasible set.

* Sum the reductions at each target. With three entries and no repeated times this ranking reduces to the issue weight times the sum of both forecast ranges.
* With equal review costs and independent intervals across physical targets, the best K distinct targets are the K largest contributions. Resolve numerical ties by target time. If one measurement appears in several rows, group those rows before measuring its effect. For MSE combine signed coefficients. For MAE check the group at each forecast knot.
* [The implementation](../../../support/benchmark/review_priority.py) uses completed forecasts, fixed weights, target IDs, bounds for MSE and a missingness mask. It needs no observed errors. This simplifies planning. It gives **no guarantee** that any review will change the winner.

The question differs from estimating test risk with active sampling or selecting a classifier on a label budget. See [Kossen et al.](https://proceedings.mlr.press/v139/kossen21a.html) and [Okanovic et al.](https://proceedings.mlr.press/v258/okanovic25a.html). We measure deterministic ranges on a fixed schedule without a probabilistic model for unobserved labels.

## One withheld hour, two fallback policies

We reuse three forecasts and the two common fallback rules on four [D3 panels](../README.md). At midnight UTC, each measured target starts a 7-day and a 27-day window, truncated at the end. We conceal verifications in that window and keep all other measurements. A choice restores a single target everywhere. Natural gaps are outside the concealment experiment. Later forecasts keep their original histories. This simulates verification access only. It is not a sensor outage or a new out-of-time validation.

Each policy has a certified winner when one entry beats both rivals for every completion, by more than 10⁻⁹ in average loss. The primary endpoint counts windows that gain certificates under **both** rules together, including cases where just one was previously missing. The winners can differ. We use fixed measured-population weights for this exercise. With MSE and [125,1000] km/s the two winners were already known for 2,865 of 3,308 windows. Of the remaining 443, at most 262 can be settled with one exact observation even in hindsight.

!Seven review rules for the measured midnight D3 panels. Maximizing width removal resolves 179 additional windows. Constant-only resolves 196. The gains vary across the four panels.

The width rule gains 179 versus **77.25 expected** for a uniform draw among disagreements, an advantage of 3.08 percentage points of the 3,308 windows. The uniform control averages all eligible choices and falls back to all concealed times when every forecast agrees. It is not a single random draw. The constant-only rule gains 196 while removing slightly less width. The extra gains come from PSP and PVO. No accuracy claim about future storms follows.

| Midnight panel | Windows | Initially unresolved | Best attainable gains | Width | Random among disagreements, expected | 400 only |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Solar Orbiter | 838 | 129 | 84 | 51 | 19.21 | 51 |
| PSP | 698 | 134 | 114 | 77 | 31.97 | 84 |
| Solar Orbiter 2026 | 174 | 141 | 34 | 32 | 14.21 | 32 |
| PVO | 1,598 | 39 | 30 | 19 | 11.86 | 29 |

* For 7 and 27 days, the width rule gains 61 and 118 windows. The random comparison gives 29.49 and 47.75 in expectation. In 91,882 windows across the other 23 daily phases the same comparison gives 5,320 versus 2,243.19 expected. Constant-only gains 5,832. Starts, phases and forecasts overlap.
* With MAE and unbounded missing values, 3,229 midnight windows already have both winners. At most 30 more can be settled by a single reveal. Width gains 26, the random comparison 3.76 in expectation and constant-only 27.
* For an available-only ranking among **three** services, the number of wrong midnight winner pairs under squared error stays at 27 after width-based review. The random comparison gives 23.98 in expectation. More certificates do not imply fewer erroneous point rankings.
* On the actual unverified hours we compute attainable narrowing only. At midnight a single exact speed could remove at most 5.97%, 4.69%, 52.51% and 1.15% of summed width in panel order. We do not know whether any of these measurements exist. We impute none.

## Could a single review refute earlier mistakes?

This is a different endpoint. The [earlier two-service study](../recovery-design.md) considered R versus S and S versus M separately, counting 6,616 contrast-specific windows. All 30 erroneous midnight orderings come from the later Solar Orbiter arc. Across the 665 possible one-hour reveals, none refutes the original mistaken claim. The [post hoc minimum](diagnostic.md) explains why counting these windows as independent mistakes would be misleading.

## Reproduction

The [paper workflow](../../../support/reproduce/VERIFY.md) includes this analysis. To add it to an earlier, completed CPU replay with a fresh review directory, run from the repository root in the same environment.

```sh
python -B experiments/time-transfer/review/run.py --run .replay/audit
python -B reproduce/check_review.py --run .replay/audit
```

For a separate input cache append `--cache CACHE` to the first command. Run `python -B reproduce/check_review.py` without arguments to test repeated targets, invalid inputs and budget optima offline. In an optional plotting environment with Matplotlib, the public summaries suffice for `python -B experiments/time-transfer/review/plot.py --results .replay/audit/review --out .replay/figures/review`.

`choose_hour.py` records choices before `reveal.py` scores them. The array digest hashes a sequence of ASCII keys in sorted order, each followed by a zero byte and the corresponding rows as eight signed little-endian 64-bit columns in row-major order. The columns are listed in `choice-seal.json`. `check.py` reconstructs the archives and checks 95,190 windows, 1,113,839 candidate restores per loss and the actual full-calendar widths. `minimum.py` is a subsequent diagnostic. Keep `*-local.*` files private.

| Public output | Unit |
| --- | --- |
| `by-phase.csv` | Panel, phase, loss, mask length and review method |
| `summary.csv` | Midnight and other phases, by panel, length and overall |
| `natural.csv` | Full calendar including real unverified targets, 24 phases and pooled |
| `mistakes.csv` | Original two-service mistakes after each single-hour rule |
| `minimum.csv` | Post hoc counts of restores needed to exclude mistaken claims |

`removed_fraction` is total width removed divided by total initial width. `pp_gained` is 100 times gains divided by all windows. For `uniform` and `informative`, post-review counts are expectations. `can_gain` is an outcome-aware upper bound. In `natural.csv` the denominator uses scheduled weights and includes only uncertainty from truly missing verifications. A zero initial width gives a blank fraction.
