# Compare two forecasts under the same outages

Use the [task registry](../../docs/TASKS.md#commands-and-compatibility) for the paper IDs and older archives.

## Task numbers

Use **R1** for Kp events, **R3** for X1+ flare days and **R2** for F10.7. The protocol is recorded in witnesses.json. The commands also accept KP, D5 and D6 as stored in file manifests. R3 loads ridge, boost and MLP references matched to the 1,062 training rows and the six masked cells available to entrants. D5 reproduces the broader fit. Both use the same query IDs. Replay reads the saved protocol, including matched-5. The radio service default uses 100 sfu on loss of the current report.

~~~sh
python analysis/tools/benchmark.py core --out numbered
python analysis/tools/benchmark.py demo R3 --out example
~~~

[Version-aware Kp training CSVs](options/README.md#use-the-version-export-with-your-own-model) · [Backup counterexample, learned radio forecasts and decision intervals](options/README.md) · [Same-window Top-K](rosters/README.md) · [Later-window replay](replay/README.md)

Use the repository root or extract the [offline kit](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/SpaceWx-Bench-Compare.zip). Use Python 3.11 and NumPy 2.2.6, with a fresh output directory per command. The scripts run locally with no compiler or credentials. They are distributed in source form and in this kit. The standalone scoring wheel does not include the scripts.

~~~sh
python -m pip install numpy==2.2.6
python experiments/certify/run.py demo KP --out trial
~~~

Read **trial/report/summary.csv**. The demo compares two example rules, saves their forecasts, replays the same missing files and checks both endpoints. Use D5 or D6 in place of KP. To reproduce the published pairs, use the commands under [Reference results](#reference-results).

## Bring a model

~~~sh
python experiments/certify/run.py prepare D6 --out data
python experiments/certify/run.py example D6 --data data --out predictions
python experiments/certify/run.py compare D6 --data data --predictions predictions/entry.csv --against predictions/other.csv --out report
python experiments/certify/run.py replay D6 --report report --out verified
~~~

Replace D6 throughout to switch tasks. Replace one or both predictions with your own CSV. The example reads only queries.csv. To compare one new model against a reference, omit `--against` and optionally add `--reference trend`. Omit both prediction files to inspect the built-in pair.

| Task | train / validation / test rows | Predictions required | Built-in pair | Other references |
|---|---|---|---|---|
| KP | 3,288 / 8,311 / 21,557 | 29,868 probabilities | residual, linear | hinge, tree, mlp, fallback (Base) |
| D5 | 1,062 / 2,377 / 6,492 | 8,869 probabilities | mlp, latest | ridge, boost |
| D6 | 6,576 / 2,082 / 5,886 | 5,886 flux estimates | trend, midpoint | bulletin, persistence |

**Files.** train.csv and validation.csv contain y. test.csv has no labels. Use training data for fitting and validation for choices. Freeze the service before test. For a submission, score **every row of queries.csv** once and save UTF-8 CSV with exactly two columns, **id,p**. Row order is free. IDs identify input options, including backups. Repeated targets are expected. Blank measurements are missing. Use each option's visible inputs alone. The protocol cannot replay a service that learns during an interruption. It does not audit how an entrant was trained.

* KP and D5 require both validation and test options. The evaluator fits per-service thresholds on intact 2024 negative cases with a 5% allowance. Alerts use strict exceedance. Forecasts must be finite probabilities in [0,1]. Existing fixed-schedule id,p files for these two tasks are accepted. For D5 the unified feature names issue_utc and target_utc correspond to issued and target in the older export.
* D6 has no alert threshold. Its validation observations are for development only. Predict full and no_prior versions for every retained issue and lead. The accepted range is 0 to 10,000 sfu as a numerical guard. Loss of the current report forces 100 sfu for both services. D6 prior-only loss can change the submitted forecast. An out-of-calendar prior remains available.
* manifest.json gives row counts, hashes and caps. Each files-*.csv maps zero-based indices to scheduled files and marks time breaks. The calendar digest covers ordered slots, file identifiers, cuts, step, run limit and cap. The compare command reconstructs these inputs and rejects changed files, mismatched calendars, duplicate IDs, incomplete predictions and invalid values.

## Read a comparison

Each row orders A and B by intact score, keeping input order on ties. **Positive favors A**. Check the names each period. The interval [low, high] contains the worst and best A minus B scores over the allowed lists. Strict superiority requires low > 0. A negative low and positive high show opposite rankings on two legal lists. A zero endpoint permits a tie. Best combines the base evaluator’s service, local, file and applicable lead bounds. See the [structured Kp controls](shared/README.md) in the repository or kit for span and segment bounds.

* summary.csv uses natural units. pairs.csv keeps integer scores and bounds, which must be divided by den. False coverage is already in hours (KP) or days (D5). D6 uses negative MAE in sfu, rounding each absolute error to the nearest 1e-7 before summing.
* witnesses.json records thresholds, missing files, both services' scores, changed detections or changed D6 predictions at each endpoint. The two endpoints may use different lists. The report includes copies of submitted predictions. Keep these private if needed.
* To check only attainability, run `python experiments/certify/verify.py report D6`. This reads the lists and replays scores without optimization. The replay subcommand additionally re-solves the problem with two algorithms and compares saved outputs.

## Reference results

Open [overview.csv](tables/overview.csv) or [the main findings and definitions](RESULTS.md). From the same root, run the following commands.

~~~sh
python experiments/certify/verify.py
python experiments/certify/checks.py
python experiments/certify/reproduce.py rebuilt
~~~

The commands check the 96 reference endpoints, test the interface and tiny calendars, and regenerate the CSV tables respectively. Compare rebuilt with [tables](tables) except for timing.csv. [Plan](PLAN.md) records the scope and stop rule. These are retrospective comparisons on archived forecasts. No new training or live receipt logs enter the analysis.

## What the inputs represent

* KP uses a native upstream forecast plus bulletin Kp, at 24 and 48 hours. The 2023 training view uses the service study's time filter. If no bulletin survives, the pinned terminal prediction applies. By default the two thresholds share a rank index and the union of negative alerts is capped at 5% in validation. Pass --per-lead to demo or compare to reproduce separate allowances. The prepared input manifest uses the shared-1 file format for either choice. Read witnesses.json for the scoring protocol. A timely detection requires at least 12 hours of notice before episode onset. Negative targets count once across leads.
* D5 uses R3+ forecasts as proxy inputs for edited X1+ flare days. Three updates are eligible before each UTC day. All-empty histories use the frozen training frequency. Unknown labels are excluded from scores. In the training export, six cells from two 27 May 2023 bulletins with uncertain early contents are blanked. Under the D5 identifier the learned references were trained on a broader 2,832-row view. For an entrant-matched reference use --against experiments/unified/stability/aligned/ridge.csv (also boost.csv or mlp.csv) with --predictions. These fits use the same 1,062 training rows with the same six blanks. D5 shares bulletins with KP.
* D6 uses F10.7 at +21, +45 and +69 hours. Development uses 2015–2020 targets with a 1 February 2021 label freeze and validation from 4 February 2021 through December 2022. The comparison retains 981 complete issues (2,943 targets by issue and lead, each with two input versions). These counts differ from the broader scalar benchmark.
* The kit starts from archived derived forecasts, labels and histories. Source reconstruction and rights information are in [SOURCES](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/SOURCES.md) and [task cards](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/docs/DATASETS.md). The code license does not change source data terms. No restricted raw observations are required to run the comparisons.
