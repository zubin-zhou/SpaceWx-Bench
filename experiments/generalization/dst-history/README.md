# Dst at +24 hours across two periods

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

[Fixed design](protocol.md) · [Source versions and fit settings](lock.json) · [Storm timing diagnostic](timing-design.md) · [Rebuild](../../support/reproduce/VERIFY.md) · Public tables

For the separate test of how validation choices affect **future quarters**, including 1976–84, see [the decision study](decision/README.md).

This test examines the size of an observed advantage when the service can use a learned fallback instead of simply carrying forward the latest Dst. The earlier evaluation uses 1985–2009 OMNI2 files. Its inputs and fits share no dates with the later study. The more recent comparison uses the original 8,760 test issues and a new, matched rolling training rule. Keep it separate from the original benchmark fit.

| Test years | Scheduled / incomplete | Native − strict with persistence | With Dst-only Ridge | Paired change [95% interval] |
| --- | ---: | ---: | ---: | ---: |
| 1997–2009 | 37,976 / 3,123 | −0.551 | −0.081 | +0.470 [+0.267,+0.702] |
| 2023–25 | 8,760 / 705 | −0.687 | −0.159 | +0.527 [+0.208,+0.885] |

All gaps are RMSE differences in nT. The native and strict services use the same tree fitted on complete histories. They agree whenever both predict. The strict service abstains on incomplete inputs. A more competitive fallback shrinks the advantage of native routing in both periods. In the earlier one, the interval on the remaining difference spans zero. Negative favors the first service.

## A separate comparison between different models

Strict tree and Dst-only Ridge use the same complete training rows. On 34,853 common older test issues, the tree leads by 0.741 nT. With persistence for missed forecasts its lead on all 37,976 is 0.170 nT and the interval spans zero. The paired change is +0.570 nT [+0.341,+0.829]. The corresponding change on the more recent calendar is +0.698 nT [+0.266,+1.175]. This test changes the scoring population and supplies a concrete service on abstentions. The model predictions are held fixed.

Adding incomplete training rows to the tree reduces measured RMSE by 0.187 nT on the earlier schedule. In the recent period it increases it by 0.068 nT with an interval crossing zero. Changing training size and missing-input exposure together does not identify their separate effects.

## Read the outputs

* `summary.csv` contains issue-, episode- and year-specific scores. `contributions.csv` gives the four availability groups. `denominator.csv` computes the direct-to-service changes from matched block draws. The 4,000 circular resamples use 28-day windows within each year.
* `severity.csv` counts issues and episodes separately. A complete-input filter drops 13 of 42 earlier measured targets at or below −200 nT from three episodes and eight of 16 later ones from a single episode. These are counts at forecast target hours, not event detection scores.
* `rotations.csv` probes that concentration after inspecting the results. Circularly shifting annual missing-input runs preserves their lengths. The fractions at least as large as observed are 7.08% and 4.27% at −200 nT. Omit the event with the most exclusions and the counts fall to 6/35 and 0/8. These offsets are a timing diagnostic under a stated reference distribution. They do not identify a failure mechanism.
* `historical-calendar.csv` and `recent-calendar.csv` give UTC issue and target pairs. `-models.csv` adds missing-cell counts and direct forecasts. Download OMNI2 to reconstruct Dst observations and persistence locally under [the provider terms](../../../SOURCES.md).

The combined runner calls `archives.py`, `train.py`, `scores.py`, `check_metrics.py`, `check_fits.py` and `timing.py`. Input checks cover the 16 annual fits. Earlier targets may enter later training after the cutoff permits it. The study uses archive-time availability proxies.
