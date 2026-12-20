# From 24-hour probabilities to timely storm warnings

This study uses a joint ceiling with strict thresholds. For the matched validation allowance and event counts in the main comparison, start with the [decision analysis](../decisions/README.md).

## Reconstruct the 104 storm warnings

Open [the offline event report](index.html) in a browser after extracting the package. For a fresh copy and four CSVs, run this at the root using Python 3.11 and the standard library.

~~~sh
python analysis/history/replay.py --out storms
~~~

Open **storms/index.html** and change the number of false alarm hours you would accept per extra detection. At 8.2 hours History and Bulletin tie. At 18 hours History and the model using both additions tie for first place among four fixed services. At 48 hours History leads. This changes the value assigned to a hit and keeps forecasts and thresholds fixed.

**allocation.csv** separates repeated alerts for one interval from repeated detections of one storm. **policies.csv** reports hits, false hours and differences from Bulletin in each window and overall. For a credit c the gain is c times delta_hits minus delta_false_h. **events.csv** and **summary.csv** retain the original Bulletin and History comparison.

 Start with 21 April 2025 at noon UTC. Of 17 storms gained over Bulletin, 12 received more than 24 hours of notice. The replay also lost two. Event identities, counts, issue times and notice come from the released storm records. The report uses stored false hours and Brier losses. [Rebuild from observations](REBUILD.md) to repeat model fitting. Open events.csv to see both warning times on every storm. A zero denotes no timely warning. The summary file separates windows before pooling.

## Read the crossing under strict cutoffs

Compare Q, Ridge, all, any in [services](data/services.csv). Relative to B, the gains in hours are **c − 33** for S (Fusion), **8c + 3** for SR (both additions) and **15c − 123** for R (History). R gains seven hits at 126 additional false hours over SR. The ratio is 18 in the pooled replay, 15 in 2025 and 25.5 in 2026. These are observed ratios. The 95% intervals in Table 5 compare each option with Bulletin at 48 hours of credit. They do not estimate uncertainty in the crossing.

## Check all study tables

Run this from the root of the extracted source, starter or repository with Python 3.11. Only the standard library is needed.

~~~sh
python analysis/history/check.py
~~~

The check recomputes differences, Holm adjustments, event counts, file budgets and the arithmetic of the reported endpoints. It reads saved summaries, including hours of notice for each storm. It does not fit models, redraw samples or solve the optimization. [Rebuild the statistics and policies](REBUILD.md) for those steps.

## Follow one comparison

In [the forecast table](data/brier.csv), filter to **Q, Ridge, all, 24**. Moving from B to R raises Brier loss from 0.044416 to 0.045068. [The warning table](data/services.csv) uses both leads, the shared fallback and validation cutoffs. With **rule = any**, the same change increases timely hits from 23 to 38 and false hours from 954 to 1,077. Crediting each hit with 48 hours gives a difference of 15 × 48 − 123 = **597 hours**. This is a scoring convention.

- [Each storm](data/notice.csv) has hours of notice by system. Zero means no timely hit. Compare **Q_Ridge_B** and **Q_Ridge_R** on **2025-04-21 at 12 UTC** (0 and 48 h) and **2026-06-05 at 12 UTC** (21 and 0 h). The [lead counts](data/lead_decomposition.csv) give 20 + 18 − 15 = 23 and 23 + 28 − 13 = 38 distinct storms. Two lead forecasts can cover the same storm.
- [Validation cutoffs](data/thresholds.csv) permit 127 distinct negative intervals across both leads. B used 111 and R used 126. In the [scalar control](data/scalar_control.csv), S and R both used 126. R gained 14 hits at a cost of 90 false hours, a utility gain of 582 hours with a paired 95% interval of [261, 909].
- [Time intervals](data/event_effects.csv) vary the composition of days. [Shared outage ranges](data/linked_bounds.csv) fix the observed storms and vary the missing files. Against B the smallest attainable hit gains for R were six in 2025 and one in 2026. The corresponding utility minima were 210 and 24 hours, optimized separately.

The starter command **try_forecast.py --replay** demonstrates a different comparison. It runs a bulletin model against Fusion with the registered inputs. The history comparison above adds external observations and refits the downstream models.

## Keys and scope

| Key | Meaning |
|---|---|
| A | Registered hourly OMNI2 records |
| Q | Archived SWPC primary wind and field streams plus Kyoto quicklook Dst. The measurement classifier retains its original annual training. The downstream models, fallback and thresholds are recalibrated using the proxy history |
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
| How sensitive is that result? | [Post hoc utility tests](data/event_family.csv) use 20,000 draws and Holm across 12 comparisons. Here false_h is *added* false time. [Conditional controls](data/conditional.csv) use 5,000 draws each. The two permutations preserve observed alarm counts within bulletin strata. They are diagnostics, not deployable systems |
| Can file loss reverse an advantage? | [Witnesses](data/linked_witnesses.csv) index [files](data/linked_files.csv) from zero within windows. Loss is capped at 5% in up to two runs, split at calendar gaps. Window budgets are separate. The 56 ranges were checked after seeing the intact results |
| What does the solver add? | [Pair bounds](data/method_pairs.csv) and [method summary](data/methods.csv) use the original 11 services, 55 pairs per window. Ind, basic, span and segment are lower and upper bounds. Greedy records attainable examples. Minimum is exact. Times and peak memory are saved measurements. [Reverse checks](data/reverse_dp.csv) count independent interval verifications across R1–R3 |

## Attribution

Kp comes from GFZ Helmholtz Centre for Geosciences, GFZ Data Services, J. Matzka and colleagues, and the contributing observatories. See [Kp](https://doi.org/10.5880/Kp.0001) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Thresholding at Kp ≥ 5 and grouping intervals produce the storm summaries here. Credit NOAA SWPC and NCEI, NASA SPDF and upstream OMNI providers, NASA CCMC ISWA, and Kyoto World Data Center for Geomagnetism. Retain provider terms and the project source notices. [Input identifiers](data/input_manifest.csv) specify the editions used. No upstream observation files or individual probability predictions are distributed here.
