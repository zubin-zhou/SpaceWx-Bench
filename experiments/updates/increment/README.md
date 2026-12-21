# Measuring conditional forecast value

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

[Study design](protocol.md) · [Level and channel checks](stability.md) · [Coverage and timing checks](support.md) · [Result tables](../../support/companions/increment) · Offline archive

Does giving a model the next forecast help? Does that translate into a better decision than carrying the latest observation forward? These can have different answers. This extension measures both on the same calendar and distinguishes access to a predicted number from access to a particular channel.

**Retrospective and exploratory.** An outside reading of the published results suggested the D2 coverage strata and five favorable D6 comparisons. The exact outside fits were unavailable. We specified and ran a separate analysis with dated source copies, a fixed training cutoff, no tuning and no search to match the suggested effects. All years had been seen. The change of regression coordinates and route diagnostics followed the first fits. The [additional checks](support.md) followed those results. There is no new blind test, causal interpretation or operational certification.

## Start here

Run from the repository root or the extracted ZIP. Use a clean CPython 3.11 environment on Windows or Linux x86-64. Use short paths on Windows and LF bytes. Verify the ZIP against the digest on the results page before extraction. Installing dependencies requires a wheel source. The experiment runs offline. Replaying the tables only needs NumPy 2.2.6.

~~~sh
python -m pip install --only-binary :all: --no-deps --require-hashes -r experiments/increment/requirements.txt
python -B experiments/increment/replay.py run
~~~

Give every command a new output directory. Look for `run/verified.json` after the last check. It lists any byte-level table differences separately from six-decimal numeric fingerprints. Independent recomputations compare the unrounded quantities with the printed cells at absolute tolerance 2e-8. The tests include input versions, forecast clocks, training eligibility, coefficient optimality, all reported interval endpoints and failures on 19 bad submissions or artifacts. The test of an alternative rule was run by the authors.

To refit the D6 regressions from the numerical release, including a separate least-squares solver, use

~~~sh
python -m pip install --only-binary :all: --no-deps --require-hashes -r experiments/increment/refit.txt
python -B experiments/increment/replay.py trained --refit
~~~

The refit checks every forecast at tolerance 1e-8 sfu. Score tables always use the sealed panel so a local reimplementation cannot silently change history. Rebuild the ZIP with `python -B experiments/increment/package.py study.zip`. Its member hashes describe exact content. ZIP compression can depend on zlib.

## D2 · Where is the advantage?

In the 48 to 24 h tree experiment the old history is common. Offer a new day of Dst (D) or wind (W). Each old or new 24-hour bundle contains 24 Dst and 96 wind values. Dst is complete in this archive. A gap is any missing cell in either bundle. At the same threshold of −50 nT, an entry needs 24 preceding clear hours. Occupancy needs any disturbed hour in the target day, including continuation. At the 24 h issue that day is starting. The units below are 1,000 times D minus W Brier loss. Negative favors D.

| Scored targets | Count | Entry | Occupancy |
|---|---:|---:|---:|
| 1975–2025 | 147,800 | +0.810 | −7.161 |
| Both complete | 85,905 | +1.708 | +0.008 |
| Any gap | 61,895 | −0.437 | −17.111 |
| 1975–96 | 63,760 | −0.656 | −16.050 |
| 1997–2025 | 84,040 | +1.922 | −0.418 |

The two partitions overlap. The early years account for 96.7% of the signed net occupancy advantage. This is a loss-sum ratio. Replacing the proportions of the four coverage cells and replacing the risks within those cells yield different attributions depending on order. Averaging the two orders gives +7.778 and +7.854 of the +15.632 late-minus-early change. There is no attribution to a physical cause. The 2026 provisional prefix has only ten 28-day blocks. Even its complete-pair occupancy difference of −9.014 is uncertain.

The 24-comparison year band for the overall tree entry effect includes zero. The incomplete-minus-complete differences exclude zero for both tree events. Complete and incomplete cases differ in activity and period. New completeness and realized events are scoring diagnostics. A policy cannot inspect them before acquiring data. The first historical period has five years with no complete pairs.

* `run/storm/risks.csv` gives learners, event rates, denominators and signed contributions. Within `1975-2025` the four disjoint rows are `both_gap`, `old_gap`, `new_gap`, `complete`. `old_gap` means only the old window is incomplete. `net_share` divides by the signed full-calendar total for the learner and event. The 2026 prefix has its own denominator.
* `case_mix.csv` partitions each subset into mutually exclusive outcomes and recent Dst status. Contributions divide by the period population. `mix.csv` compares periods and event mixtures. `matched.csv` contrasts pooled and standardized effects on common support, reporting exactly how many keys remain. `masks.csv` gives the existing 22 earlier wind masks on later outcomes. Repeated donor masks reuse targets.
* `run/wind/severity.csv` distinguishes missing individual values, hours with a complete vector, and entire absent histories. `new` pools old windows. `joint` counts disjoint coverage cells. Empty effects remain blank. Every `intervals.csv` names its family, unit and block length. `deleted.csv` and the severity deletion ranges describe the influence of years and blocks.

## D6 · What is already available?

Compare the same-day observation x and its accompanying prediction f in the eligible Report of Solar-Geophysical Activity (RSGA). Predictions target observed Penticton 10.7 cm flux. The archived Daily Solar Data (DSD) integer is used only for labels. Decide at 23 UTC to nominal 20 UTC one, two or three days later. These lead times are distinct from the 24, 48 and 72 h baseline. The later of the upper end of the printed minute and the archive modification time is an eligibility proxy. There is no receipt log.

Every column below compares a fit with and without the current forecast on the same 1,004 targets from January 2024 through September 2026. At each lead, 983 have a usable pair. Both arms make the same fallback decision on the other 21. On 13 current pairs per lead the same-copy observation differs from the DSD value for the observation date. Using a later verification as a feature would change this experiment.

| Base information | 21 h | 45 h | 69 h |
|---|---:|---:|---:|
| H, level and observation history | −1.225 | −1.599 | −1.627 |
| P, H plus earlier forecasts of this target | −0.814 | −1.080 | unavailable |
| G, fixed level offset and observation changes | −0.600 | −0.921 | −1.083 |
| Q, G plus earlier forecasts of this target | −0.456 | −0.614 | unavailable |

Entries are changes in MAE (sfu). All ten increments remain negative under the combined 56-comparison bands with both block sizes and both date alignments. P and Q cannot add older same-target RSGA guidance at 69 h. These effects concern specified models. H at 21 h improves from 9.74 to 8.52 but misses the 7.71 of x. No comparison of a G or Q augmentation with the fixed half blend supports a stable improvement across both block sizes. Given earlier forecasts and the other two same-issue fields, all three added-field effects are inconclusive. Shared content can have value with little marginal value in a second copy.

* `run/views/Y-h` contains only the permitted training labels and test features for a fold. The largest eligible DSD release is earlier than 5 December of the previous year at 00 UTC. In 2024, 2025 and 2026 there are respectively 273, 634 and 995 paired training examples per lead. `run/menu/sources.csv` records each input and its time. `current` identifies the fallback source when `pair=0`.
* `run/radio/comparisons.csv` and `run/stress/scores.csv` report controls and matched scores. `calendar` includes all scheduled days, `pair` requires x and f, `both` additionally requires an old same-target prediction. `support.csv` counts unavailable lags **among current pairs**. `prior` counts schedules with any old prediction. `revised` counts observation differences, without deciding which report is correct. `identity.csv` gives the additive loss check. `levels.csv` describes level shifts and unstandardized slopes on changes.
* Inputs are differences from x. `lag1` through `lag7` are before the origin, `rot27` and `rot54` before the target. `old1` and `old2` use the earlier origins. An absent input has zero difference and an absence flag. `step` is f minus x. `other1` and `other2` are the two remaining horizons in ascending target order. The fitted changes use training-standardized columns and penalty 10. L uses x, H adds lags, P adds old forecasts, S adds sibling fields. G and Q keep the unit offset x without estimating a second coefficient on x. The `copy` and `innovation` checks are defined in the study design.
* `run/stress/routes.csv` records the substitutions. A raw f or DAYPRE column in a row without a pair never overrides a common fallback. `earlier_print` requires a qualifying current issue to define the cutoff. `route_parts.csv` partitions the calendar. `run/timing/screen.csv` retains the raw comparison and repeats the earlier extreme-number screen. The 69 h raw route difference of −0.160 sfu becomes +0.070. Both same-minute differences are in the original files. No digit is repaired.
* `run/timing/origin.csv` couples all targets with the same origin date. The main bands couple by target date. All bands are conditional on the fitted models and fixed archive. Maximum absolute standardized deviations use 10,000 paired draws. Separate families do not imply a study-wide confidence level.

## Supply your own model

After the first replay, run the standalone example in a fresh folder.

~~~sh
python -B experiments/increment/demonstrate.py run/views demo
~~~

Replace `example.py` using `--model path/to/trusted_model.py`. Only run code you trust. The driver calls your file as `python -IB model.py INPUT OUTPUT` on each side of each of nine annual problems. It sets the working directory to INPUT. It expects a CSV at OUTPUT. Use `train.csv` and `test.csv` from this input only. Read `task.json` for the split and hashes. The two arms differ only by the new `step` column. The default demo allows older forecasts on both sides. Use `participant.py export run/views tasks` without `--older` for history alone.

1. Fit the same procedure independently to each arm. No outcome from a later split, sibling field, inferred test truth or archive correction is permitted. The folder convention limits accidental reuse. It cannot prevent intentional access to public labels.
2. Write exactly `target_utc,lead,decision_utc,as_of_utc,prediction`. Copy the first three keys. Use UTC timestamps ending in Z at integer seconds. `as_of_utc` must be between the supplied latest input release and the deadline. Return one finite value per key. When `pair=0` use x. Duplicate, missing, off-grid and future records fail.
3. To score your own files without running the driver, put `base.csv` and `plus.csv` under each `predictions/Y-h/` directory. Run `python -B experiments/increment/participant.py score run/views predictions submission`. Report which history was used. The result includes scheduled and issued-only changes, year cuts and simultaneous intervals against the base, persistence and halfway rule.

## Sources and upstream checks

The source cutoff remains 13 December 2026, 15:09:54 UTC. Prior study cutoffs still apply. The archive contains numerical tables and derived statistics. The [software license](../../../LICENSE) does not supersede provider terms. Cite the data providers and the benchmark. This historical experiment is unsuited to autonomous warnings.

* D2 uses NASA SPDF OMNI2, Kyoto WDC Dst and original contributors. The [D2 data guide](../refresh/sources.md) lists the sources, credits and processing. OMNI2 and final Dst are retrospective products. The simulated delay cannot establish real-time availability.
* D6 uses NOAA SWPC and USAF forecasts, NCEI retained reports, the Iowa Environmental Mesonet archive, and the Canadian solar radio observations. See the [D6 provenance and source terms](../../generalization/radio/sources.md). The original [screen](../../generalization/radio/curation.md) is a sensitivity check. Both observation and prediction errors can be correlated across archives.
* The complete repository includes programs for optional upstream audits. [Reissue D2 from fixed source versions](../refresh/raw.md), then run `tree_cells.py OUT --fitted REISSUE/fits/main/fitted --early DIR1 --middle DIR2 --extra DIR3 --late DIR4` and `wind_support.py rebuild OUT2` with those same options. The scripts are under `experiments/increment/`. Annual OMNI2 starts in 1974 for the first check and 1963 for the second. DIR1 covers years before 1985, DIR2 through 2009, DIR3 holds 2010 and the pinned 2026 prefix, DIR4 holds 2011–25. With `--last 2025` both checks omit the 2026 source. This assumes the annual prediction files already exist. It does not refit them. Changed upstream bytes halt verification.
* With the original D6 caches in the source checkout use `python -B experiments/increment/audit_raw.py later.zip DAYPRE_FOLDER DSD_FOLDER rawcheck`. It verifies the RSGA members, four IEM DAYPRE ZIP inventories for 2023–26 and 15 quarterly DSD files against the pinned archive. The two conflicted RSGA dates remain excluded. This upstream path is optional and depends on historical versions.
* `data/tree.json` gives the axes of the block loss sums and the original reissue provenance. `data/wind.json` gives scalar bins and vector masks. The final axis of `wind.npy` and `vector.npy` contains count, entry count, occupancy count, D minus W loss sums for the two outcomes and the sums of complete hours in the old and new windows. These arrays are indexed by year from 1975 and January-anchored 28-day block. `wind.npy` then indexes old by new scalar bin. `vector.npy` instead indexes the masks. Use NumPy with `allow_pickle=False`.
