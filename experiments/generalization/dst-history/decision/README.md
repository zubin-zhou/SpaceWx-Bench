# Would a different validation score change the next quarter's forecast?

The [analysis plan](protocol.md) and [archive identities](lock.json) preceded fitting the additional 1975–84 forecasts. We had already studied the two later forecast rosters. We report those periods as descriptive comparisons. The three periods have separate training and test histories. The targets are public historical Dst values. Availability here means availability in the replay.

**Dependence on the backup.** These results use persistence. A [follow-up on the same issues](backup/README.md) lets the fitted tree handle incomplete histories. The 1976–84 Service advantage then falls from 2.182 to 0.005 nT. The fixed native tree has the lowest point error.

## Decision

Every three hours a strict tree (T) uses a complete 24-hour history of Dst and four solar-wind variables, or abstains. Ridge (R) uses Dst only. Both train on the same complete rows, with a new model each year. The lead is 24 hours. A missing T forecast falls back to the last eligible Dst value.

At the start of a quarter, use 2,696 previously generated forecasts per service over the 337 days ending 28 days before the decision. **Common** compares errors on direct forecasts both supplied. **Service** compares all issues with the fallback. Each chooses the lower RMSE and deploys its choice for the next quarter with the same fallback. Allowing each candidate to use its own support gives another comparator in the tables. Fixed T and fixed R make no validation choice. The hindsight best of T and R in each quarter is available only for analysis.

## Next-quarter errors

RMSE is pooled over all test issues within a period, in nT. A negative difference favors Service. The first year of forecasts feeds validation. The final day of each archive is omitted for target availability.

| Test | Issues | T missed | Different choices | Service wins when different | Common | Service | Fixed T | Fixed R | Service − Common |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1976–84 | 26,296 | 75.3% | 27/36 | 26/27 | 23.583 | 21.401 | 24.035 | 21.401 | −2.182 |
| 1998–2009 | 35,056 | 8.5% | 17/48 | 5/17 | 19.428 | 19.389 | 19.440 | 19.654 | −0.039 |
| 2024–25 | 5,840 | 8.1% | 2/8 | 0/2 | 24.079 | 24.374 | 24.079 | 24.585 | +0.296 |

!Share of issues without a direct tree prediction in each test quarter, and the two validation rules' difference in the subsequent quarter.

* **1976–84.** Service always chose R, matching a fixed strategy. The 27 disagreements affect 19,728 issues. The pooled MSE difference has a +5.05 nT² contribution from complete histories and −103.19 nT² from incomplete histories. As a post hoc diagnostic, excluding the five test quarters with no direct T forecasts leaves 31 quarters and 22,656 issues. The gap is still −1.980 nT. The diagnostic uses future coverage only to describe results, never to make choices.
* **Other periods.** A different validation choice often changed later predictions. It did not reliably improve later scores. In 1998–2009 the slight pooled gain coexists with losses in 12 of the 17 quarters that differ. The size of the errors matters.
* **Uncertainty.** Reusing the same test years for both rules in 10,000 bootstrap draws gives 2.5th and 97.5th percentiles [−3.019,−1.370] and [−0.282,+0.198] nT in the first two periods. Circular two-year blocks give [−3.162,−1.284] and [−0.294,+0.222]. The early leave-one-year-out range is [−2.383,−1.824]. We omit resampling intervals with fewer than five years. Training and validation periods overlap within an era. Quarters are dependent, and these conditional checks keep models and selections fixed.

As a negative control, replacing a missed T forecast with R makes the service MSE gap equal the common MSE gap times the common share. There were no changes of choice under this control across 92 quarters. The results show that how we score missing forecasts can affect later decisions. They do not establish that adaptation is necessary, that one selector always wins or that missingness alone explains differences across periods.

## What if the forecasts are held fixed?

A [controlled delivery study](delivery/README.md) keeps the forecast values, backup, observations and validation periods fixed. It simulates missed deliveries of the strict tree after fitting. On 1998–2009 data, the relative comparison changes as deliveries decrease, including when both selectors suffer higher absolute errors.

## Inspect and reproduce

Follow the [extended CPU replay](../../../support/reproduce/VERIFY.md). The following files are in `.replay/audit/decision`. The public outputs also allow checking the pooled contrast without downloading observations.

| Output | Contents |
| --- | --- |
| `early-calendar.csv` and `early-models.csv` | 29,216 origins including the validation year, target times, input gaps and forecasts |
| `choices.csv` | Validation dates, coverage and errors, decisions sealed before evaluating them |
| `quarterly.csv` | Test coverage, deployed choices, losses and the hindsight reference |
| `annual.csv` and `summary.csv` | Pooled errors, excess MSE, uncertainty and decomposition |
| `verification.json` | Independent parsing, fits, timing, choices, perturbation and score checks |

Run `python -B experiments/dst-history/decision/diagnostic.py .replay/audit/decision` to reproduce the post hoc calculation. To rebuild the figure in a separate NumPy and Matplotlib environment, run `python -B experiments/dst-history/decision/plot.py --results .replay/audit/decision --out .replay/figures/decisions`. Raw measurements and persistence values stay local. Please credit [OMNI2 and WDC Kyoto](../../../../SOURCES.md).
