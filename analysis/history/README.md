# From 24-hour probabilities to timely storm warnings

**Scope.** These study-specific records include annual-update controls. Use the [V12 Frozen guide](../../docs/FROZEN.md) for current D7/R1 scores and paired comparisons.

This study uses strict thresholds under a joint ceiling. For the matched validation comparison, see [the primary replay](../decisions/README.md).

## Reconstruct the 104 storm warnings

Open [the offline event report](index.html) in a browser after extracting the package. For a fresh copy and four CSVs, run this at the root using Python 3.11 and the standard library.

~~~sh
python analysis/history/replay.py --out storms
~~~

Open **storms/index.html** to compare the four services at different values of a warning, holding forecasts and thresholds fixed.

The lead overlap table counts each storm once even when both leads issue an alert.

On 30 October 2025 at 09 UTC, examine which lead gives the first warning.

## Read the crossing under strict cutoffs

With proxy wind and the joint ceiling, ridge History covers 30 storms at 897 false hours and Bulletin covers 24 at 942. Matching the validation counts changes the comparison to 30 versus 29.

## Check all study tables

Run this from the root of the extracted source, starter or repository with Python 3.11. Only the standard library is needed.

~~~sh
python analysis/history/check.py
~~~

The check recomputes differences, Holm adjustments, event counts, file budgets and the arithmetic of the reported endpoints. It reads saved summaries, including hours of notice for each storm. It does not fit models, redraw samples or solve the optimization. [Rebuild the statistics and policies](REBUILD.md) for those steps.

## Follow one comparison

In [the forecast table](data/brier.csv), select Q, Ridge, all, 24. Brier loss rises from 0.044416 to 0.045003. [The warning table](data/services.csv) combines both leads and applies the reserve.

- [Storm notices](data/notice.csv) give hours of notice. Zero means no timely alert.
- [Validation cutoffs](data/thresholds.csv) permit 127 distinct quiet targets. B uses 111. R and S each use 127. In the [scalar control](data/scalar_control.csv), R gains five hits and saves 138 false hours relative to S.
- [Time intervals](data/event_effects.csv) vary the composition of days. [Shared outage ranges](data/linked_bounds.csv) fix the observed storms and vary the missing files. Against B the smallest attainable hit gains for R were +1 in 2025 and −2 in 2026. The corresponding utility minima were 69 and −54 hours, optimized separately.

The starter command **try_forecast.py --replay** demonstrates a different comparison. It runs a bulletin model against Fusion with the registered inputs. The history comparison above adds external observations and refits the downstream models.

## Keys and scope

| Key | Meaning |
|---|---|
| A | Registered hourly OMNI2 records |
| Q | Archived SWPC plasma and field plus provisional Kyoto Dst from OMNI2. Q is the proxy slot in the code. |
| AQ | Keep the A fits and thresholds, switch only the test inputs to Q |
| Q1 | Keep the Q fits and thresholds, add an hour of delay at test time |
| B, S, R, SR | Bulletin and lead alone, with a measurement probability, with 24 hours of history, or with both |
| any, first, quiet24 | Any timely hit on consecutive positive bins, first bin only, or groups separated by 24 quiet hours. Require 12 hours of notice before onset |
| H, U | Timely hits and 48 times hits minus false hours. Each negative 3-hour target counts once across leads |

Training uses 2023 and selection uses 2024. The test windows cover February–December 2025 and January–September 2026. D7 scores 4,840 targets at 24 hours. R1 aligns both leads on 4,824 targets. The proxy and registration differ in sampling, propagation convention, missingness and revisions. There are no receiver logs. The test periods had been inspected before this study.

## Find the evidence

| Question | Saved evidence and interpretation |
|---|---|
| Does history lower loss? | [Twelve gains](data/gains.csv) compare B with R and S with SR within model families. Positive values mean lower loss with history. [Six source contrasts](data/source_change.csv) take Q minus A for the S and R gains against B. Each family uses its own Holm adjustment. The main span is 28 days. One source contrast passes only at 56 days |
| Is the gain model-specific? | [Input changes](data/inputs.csv) and [interactions](data/interaction.csv) give LightGBM gain minus ridge gain in each task's units. The panels overlap. Five of 13 differences pass adjustment, including two of the five with opposite signs. Three come from the same D6 dates |
| Does an alert improve? | [Event differences](data/event_effects.csv) compare with the within-product bulletin ridge. Positive saved_h means less false time. [Source differences](data/source_event_change.csv) compare these relative changes across products. Both use 3,000 paired circular 27-day resamples within windows |
| How sensitive is that result? | [Utility tests](data/event_family.csv) use 20,000 draws. None of the 12 contrasts passes Holm correction. [Conditional controls](data/conditional.csv) use 5,000 draws each. |
| Can file loss reverse an advantage? | [Witnesses](data/linked_witnesses.csv) index [files](data/linked_files.csv) from zero within windows. Loss is capped at 5% in up to two runs, split at calendar gaps. Window budgets are separate. The 56 ranges were checked after seeing the intact results |
| What does the solver add? | [Pair bounds](data/method_pairs.csv) and [method summary](data/methods.csv) use the original 11 services, 55 pairs per window. Ind, basic, span and segment are lower and upper bounds. Greedy records attainable examples. Minimum is exact. Times and peak memory are saved measurements. [Reverse checks](data/reverse_dp.csv) count independent interval verifications across R1–R3 |

## Attribution

Kp comes from GFZ Helmholtz Centre for Geosciences, GFZ Data Services, J. Matzka and colleagues, and the contributing observatories. See [Kp](https://doi.org/10.5880/Kp.0001) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Thresholding at Kp ≥ 5 and grouping intervals produce the storm summaries here. Credit NOAA SWPC and NCEI, NASA SPDF and upstream OMNI providers, NASA CCMC ISWA, and Kyoto World Data Center for Geomagnetism. Retain provider terms and the project source notices. [Input identifiers](data/input_manifest.csv) specify the editions used. No upstream observation files or individual probability predictions are distributed here.
