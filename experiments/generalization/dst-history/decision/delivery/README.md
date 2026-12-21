# What happens if the same model delivers fewer forecasts?

[Recorded design](protocol.md) · [Original quarterly choices](../README.md) · Four public tables

The 1976–84 comparison had much lower tree coverage than the two later periods. The archives also differ in their training data and storms. We ask a narrower question. Holding the weather, inputs, predictions and backup fixed, can a change in delivery alone alter which service is chosen and how it fares next quarter?

This is a secondary simulation on **known historical forecasts and outcomes**. We fixed the intervention and endpoints before computing their results. No new model, input corruption or independent test data are involved. We never discard a test issue.

## Intervention

Each quarter, choose a complete-input tree T or Dst-only Ridge R using the same 337-day validation period ending 28 days before deployment. **Common** compares only issues on which both deliver. **Service** evaluates all issues with persistence P filling missed T forecasts. P uses the last eligible Dst bin. Ridge continues delivering every forecast. T is the only affected service. Both selectors deploy with the identical fallback.

Suppress an additional fraction p of **originally available** T forecasts. Keep every original miss. First specify a constant suppression probability before both validation and deployment. With B denoting the original tree service including P on missing forecasts, the new expected squared loss of this service at an issue is

```text
(1 − p) (B − y)² + p (P − y)² .
```

Average the two losses, not the predictions. The same retention factor cancels in the common comparison of expected sums to expected counts. The analytic Common choice therefore stays fixed. The Service choice need not. Take the square root after pooling expected MSE over the subsequent test issues. This differs from averaging the RMSEs of realized schedules.

## Primary panel, 1998–2009

All 48 quarterly decisions and 35,056 test issues are retained. Errors and gaps are in nT. The gap is Service minus Common. Unchanged keeps the original Service choices while deliveries degrade. It differs from keeping Common and from always choosing one model.

| Additional misses | Delivered | Service chooses T | Choices differ | Common | Service | Unchanged | Fixed T | Fixed R | Gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0% | 91.54% | 28 | 17 | 19.428 | 19.389 | 19.389 | 19.440 | 19.654 | −0.039 |
| 25% | 68.65% | 15 | 30 | 20.300 | 19.565 | 19.860 | 20.367 | 19.654 | −0.735 |
| 50% | 45.77% | 4 | 41 | 21.136 | 19.633 | 20.319 | 21.253 | 19.654 | −1.504 |
| 75% | 22.88% | 0 | 45 | 21.941 | 19.654 | 20.768 | 22.103 | 19.654 | −2.286 |

At 75%, Service changes 28 decisions. Common and Service disagree for 45 quarters covering 32,872 issues. Service wins 42 of these quarters. The change in the gap from 0% to 75% is **−2.248 nT**, with a 95% paired whole-year interval of [−2.876, −1.532]. The two-year block interval is [−2.979, −1.305]. Omitting each year in turn gives [−2.375, −2.067]. Resampling holds the fitted models and decisions fixed.

Both selectors have higher absolute error. Service loses less and beats leaving the original Service choices unchanged by 1.114 nT. **It always chooses Ridge at the highest rate**, tying a fixed service. Conditional on the assumed delivery policy, selection on the overlap can miss the cost of a backup. These comparisons do not show that adaptive selection beats a strong fixed choice.

!Common and Service error on the same Dst quarters as missed forecasts increase. Analytic service gaps and the ranges over realized phase offsets are shown separately for all periods.

In the right panel, symbols give the analytic gaps. Vertical spans give the full range across realized four- and 28-day cycles together. These spans describe sensitivity to outage timing. They are not confidence intervals.

## Realized outages and other periods

Recompute both choices using only delivered forecasts under all start positions of two periodic schedules. A four-day cycle loses one, two or three consecutive days. A 28-day cycle loses seven, 14 or 21 days. When all phases are combined each issue has exactly the same exposure as in the analytic calculation. The individual choices can differ. Pool squared losses over issues and phases before taking roots.

| Test | Analytic gap at 0% | Analytic gap at 75% | 4-day pooled gap at 75% | 28-day pooled gap at 75% |
| --- | ---: | ---: | ---: | ---: |
| 1976–84 | −2.182 | −2.743 | −2.719 | −2.538 |
| 1998–2009 | −0.039 | −2.286 | −2.101 | −2.054 |
| 2024–25 | +0.296 | −3.708 | −3.600 | −3.319 |

* In 1998–2009 at 75%, all 32 phases favor Service, with gaps ranging from −2.457 to −1.755 nT. The two sets of phases reuse the same historical records. They are not independent samples.
* The 1976–84 analytic Service choice already used Ridge throughout. The recent test contains only eight quarters. We omit resampling intervals with fewer than five years.
* Four phase-specific validation windows have no shared issue, all in the earliest era. Common selects Ridge in that case. With Ridge itself as backup both rules agree in all 9,200 quarter-by-setting cases. This checks that the result depends on what replaces a missing forecast.
* A repeated cycle of missing predictions is a controlled test. Storm-linked outages might also change the inputs and fit. We cannot attribute all differences between historical periods to delivery.

## Reproduction

The [single CPU command](../../../../support/reproduce/VERIFY.md) includes this study. To add the test to an earlier extended run, from the root use `python -B experiments/dst-history/decision/delivery/run.py --run .replay/audit`. Supply `--cache CACHE --expected REFERENCES` for external caches. Do not reuse an existing analysis output directory. For the figure, use Matplotlib and NumPy separately with `python -B experiments/dst-history/decision/delivery/plot.py --results .replay/audit/delivery --out .replay/figures/delivery`.

| Output | Interpretation |
| --- | --- |
| `choices.csv` | Validation choices before test scoring, 92 quarters × 100 settings |
| `quarters.csv` | Corresponding test counts and MSEs by method |
| `comparisons.csv` | One row per setting and era. `days=0` indicates analytic results |
| `rotations.csv` | Pool over all offsets of a given cycle. Counts repeat each issue once per phase |

`pct` is the added failure percentage. `phase` is the day offset relative to 1970-01-01 UTC. `delivered` is an expected count for the analytic comparison. `change` compares each gap to the original p=0 gap. `vs_unchanged` compares Service to unchanged choices under the **same** test intervention. The separate verifier represents probabilities using four equal copies of each issue. It independently reconstructs availability from fixed-width OMNI data and checks every reported field. Do not redistribute the raw archive. See [data terms and credits](../../../../../SOURCES.md).
