# Forecast records and reliability evaluations

Run from the repository root with Python 3.11 and NumPy 2.2.6. Use fresh output folders.

    python analysis/tools/benchmark.py catalog
    python experiments/resource/example.py flux
    python analysis/tools/benchmark.py core --out comparisons

The first command audits all 13 test folds. The second trains history ridge and ridge with the issued forecast, submits 5,886 options per model for R2 and replays the two extreme file lists. The third checks the separate 48-pair core roster. The larger R1 study uses eleven services. [Submission format](../certify/README.md) · [Full score study](../unified/README.md) · [Development data](../../docs/DATASETS.md) · [Terms](../../SOURCES.md)

## Tables and units

[Baseline and sample checks](tests/README.md) include additional attention models, bulletin ablations, label coverage, probability calibration and time filters.

[Appendix H](surya/README.md) reports the image-only Surya comparison on matched subsets. D5 is a validation diagnostic and has no image score on the test calendar.

* [Registry](registry.csv) lists inputs, target, fit sizes, test dates and the SHA-256 of each exported test CSV. [Schedule](schedule.csv) contains decision keys without outcomes. The key is task, fold, UTC issue, UTC target and group. Lead is measured to the named target time. A day label can represent a full UTC day. [Original fold manifest](manifest.csv).
* [Development scores](development.csv) report 75 panels. Do not sum panels over verification products or clocks. Smaller is better. Blank entries are unscored. Rule is persistence, a bulletin rule or the native Kp model. Classic and neural use validation selection. The patch field in development.csv is the temporal patch mixer. Table 3 uses patch attention from tests/deep.csv. Use `python analysis/tools/benchmark.py tables --out tables` from the repository root for distinct columns and a cell-level source map. The two frozen models use the target series only. No event probability adapter is fitted.
* [Option join](bridge.csv) retains every D7, D5 and D6 key and the number of test prediction options. Zero may mean an ineligible call or an automatic fallback. Apply the [reliability calendars](calendars) before scoring. Group by both issue and target. Reusing an option for a different vintage leaks information. R1, R2 and R3 use protocols T1, T3 and T2. R3 fits 1,062 screened training rows. The D5 development fit is different.
* [Equal histories](model/metrics.csv) gives loss and loss minus matched ridge. Compare bolt and chronos2 with matched. The selected and ridge columns in the development table use task inputs. Here with_bulletin adds the issued prediction to matched. [Training choices](model/choices.csv) · [Coverage](model/coverage.csv) · [Persistence contrast](alt/metrics.csv). Direct excludes automatic routes. Outside contains 69 D6 calls excluded from R2.
* [R2](pairs) stores pairwise summaries. Directory names list entry then other. Read columns a and b for orientation. A positive difference in negative MAE favors a. The example checks a gain of 0.366819 sfu with shared limits 0.270112 and 0.490318. These are attainable extrema on fixed dates.
* [Event decomposition](rare/brier.csv) uses intact R3 predictions. Weighted is the signed contribution to the all-day mean. [Omissions](rare/omission.csv) remove one block containing X1+ days at a time. [Alerts](rare/alerts.csv) counts R1 strong-event hits or R3 positive days alongside the full false burden. [Activity](activity) includes target blocks, storm groups and R2 interactions. The flux change based on realized observations is retrospective.

## Regeneration beyond the offline example

Full fitting requires matching provider editions, external model weights and intermediate training outputs. Use the [input checkout](https://github.com/zubin-zhou/SpaceWx-Bench/tree/04469052ca076e391f144ed11348818bda887ac5) and [neural environment](../neural/README.md). The research scripts retain their original directory layout. The earlier short-history radio forecasts are intermediate checks only. Use spacing.py for all reported D6 and R2 frozen forecasts.

1. Copy research/prior and research/prev into a fresh scratch folder. Link prior/src to the input checkout and prev/prior to the absolute prior directory. Set PYTHONPATH to prior/src. Use the [development export](../../docs/DATASETS.md) for each key including KP for D7, with matching calendars for D1–D3. Export into tables/KEY. Copy manifest.csv and development.csv into a fresh result folder. Run calendar_index.py TABLES RESULT. For bridge.py RESULT prepare the three test exports in RESULT/T1, RESULT/T2 and RESULT/demo/data respectively. The original export hashes depend on CSV serialization.
2. From prior/src run the scripts from prior using absolute paths and output folders under prior. Run submit.py demo and audit.py a4 (Linux, g++ 11.5) and controlled_run.py ctrl1. Prepare D1–D3 in prev/fit/local and train D1 D2 D3 D6 to prev/fit/run. Run foundation.py FIT WEIGHTS fm4, history.py FIT WEIGHTS hist1 and lag_control.py hist1. Use entrants.py demo ent1, radio.py demo/T3 WEIGHTS radio1 and score.py demo ent1 radio1 score1. Use the absolute FIT and WEIGHTS paths.
3. We used Python 3.10.19, NumPy 1.26.4, CPU torch 2.4.1, scikit-learn 1.7.2, transformers 5.5.3 and threadpoolctl. Retrieve amazon/chronos-bolt-tiny at a0e552de83495b5c28c14c71c374f3e33280b340 and amazon/chronos-2 at 29ec3766d36d6f73f0696f85560a422f50e8498c under WEIGHTS/chronos_public and WEIGHTS/chronos2_public. See foundation.py for file and wheel hashes. The D1 horizon exceeds Bolt's recommended length.
4. From prev run prep.py, analyze.py first, sensitivity.py fixed, cases.py c2 and attribution.py add. Run spacing.py fit WEIGHTS aligned with stdout saved in aligned.log. Create reports and run rerun.py. The aligned results preserve missing days in each lead's input. From the scratch root run matched.py model, persist.py alt, pairs.py and rare.py using the scripts in this folder. The scripts access prev by relative path. Use one OpenBLAS thread for the numerical checks.

Research scripts use internal T identifiers for versioned inputs. Keep the original output paths for exact checks. Neither archive timestamps nor the outage budgets establish actual delivery times.
