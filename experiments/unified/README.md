# Three tasks, one shared-outage protocol

Use the [task registry](../../docs/TASKS.md#commands-and-compatibility) for the paper IDs and older archives.

[Task registry](../../docs/TASKS.md) · [Scores, outages and physical references](../../experiments/unified/scope/README.md)

[Paper and figure guide](../../paper/README.md) · [Ranking stability](stability/README.md) · [Decision study](decision/README.md) · [Losses and witnesses](decision/out/rosters.csv) · [Endpoint error and cost](decision/out/efficiency.csv)

From the full repository root or the extracted comparison kit, use Python 3.11 and NumPy 2.2.6. The [entry point](../../analysis/tools/benchmark.py) runs offline. Use new output directories.

~~~sh
python analysis/tools/benchmark.py views --out examples
python analysis/tools/benchmark.py core --out core
~~~

R1 covers Kp events, R3 flare days and R2 radio flux. The numbered core uses entrant-matched R3 fits. The all and matrix commands retain the broader D5 training fit. To rebuild the expanded cross-score results use the full checkout and GCC on Linux or x64 MSVC on Windows with python analysis/tools/benchmark.py study --out rebuilt. For paired time resampling and fixed decision rules use python experiments/unified/time/run_all.py time-out.

The first command exports options, scores two example entries and directly replays the lists for every task. Inspect examples/R1/report/summary.csv and witnesses.json. The second recomputes all 48 pairs in the six/four/four service pools, checks R1 and R2 against the [reference table](matrix/out/pairs.csv) and R3 against the [matched fits](stability/out/d5_pairs.csv) and writes summary.csv and pairs.csv. R1 expands to eleven services in the full study. These additional predictions have different training inputs.

|Task|Unit|Missing input|Validation|Core pairs|Strict, separate to shared|
|---|---|---|---|---:|---:|
|R1|Timely threshold event|Next eligible version, then Base|Joint 5% negative bins|30|8 to 9|
|R3|Verified X1+ day|Remaining updates, then training frequency|5% negative days|12|0 to 0|
|R2|Negative mean absolute error|Prior-aware rule, 100 sfu for missing current|Fixed rules|6|0 to 5|

See the [protocol sensitivity study](stability/README.md) for the same-pair analysis and aligned D5 forecasts.

## Bring a forecast

Replace R1 with R2 or R3 throughout. The example step creates sample CSV files. Replace entry.csv with your predictions or supply a new path. Use one id,p per query. Predictions are probabilities for R1 and R3 and flux in sfu for R2. Task-specific features, validation labels, data limitations, accepted reference names and input checks are in the [file contract](../certify/README.md#bring-a-model).

~~~sh
python analysis/tools/benchmark.py prepare R1 --out data
python analysis/tools/benchmark.py example R1 --data data --out predictions
python analysis/tools/benchmark.py compare R1 --data data --predictions predictions/entry.csv --against predictions/other.csv --out report
python analysis/tools/benchmark.py replay R1 --report report --out checked
~~~

Omit --against to compare with a built-in service or use --reference NAME. The output puts the intact leader first and divides by the score denominator in summary.csv. Check a and b before interpreting the sign. Positive low means a wins on every allowed list. Zero permits a tie. Negative low and positive high mean either service can win. The witnesses file retains thresholds, file IDs and endpoint scores. Replay checks both outcomes and regenerates the report. The checkout, kit and direct command default to joint-5. Add --per-lead to KP demo or compare for separate caps. Joint calibration uses a shared rank with at most 5% validation negatives alerted at either lead. The prediction CSVs are interchangeable. The report records the protocol.

## Reproduce the study

- [Matrix](matrix/out/matrix.csv) and [windows](matrix/out/summary.csv) include the expanded eleven-service pool. Select joint5 for KP, original for D5 and D6. Use H or negMAE, pct 5 and runs 2. free removes the run cap. An empty file list denotes intact. Join identifiers to [files](matrix/out/files.csv) by calendar. Divide raw endpoints by den. A strict lead counts once per pair per window. Retained services have no single strict dominator. Joint calibration and the file budget are independent choices.
- [Algorithm checks](matrix/out/benchmark.csv) use original per-lead KP calibration and the core pools. [Validation and test alarms](matrix/out/alarm.csv), [intact scores](matrix/out/intact.csv), [protocol changes](matrix/out/changes.csv) and [sampling results](matrix/out/samples.csv) keep their denominators separate.
- [Fallback policies](transfer/out/kp_changes.csv) use rotation −1 for common Base and 0 through 4 for cyclic assignments of five training-only calibrators. Compare per, joint_locked and joint_refit. [History](transfer/out/hist_summary.csv) distinguishes fixed26, recal26 and refit26. [Alarm rates](transfer/out/hist_rates.csv) give the median over services. [Cyclones](transfer/out/ep_summary.csv) use H for a first crossing of 64 kt, both for dual coverage, repeats for duplicate credit and onsetMAE for a post hoc restriction to onset forecasts. [Storm coverage](transfer/out/ep_storms.csv) includes unmatched storms.
- Full table builds use Windows x64, MSVC 14.44 in the native tools shell, Python 3.11.14 and NumPy 2.2.6. RAW holds the 362 original NHC files at paths in the [manifest](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/reliability/external/sources/nhc.json). Obtain them under the [provider terms](../../SOURCES.md). The first command needs no RAW files. The second checks their hashes and the five prediction hashes. Each output directory must be new. The C++ code accelerates the full sweep. Neither the core matrix nor new model entry requires compilation.

~~~sh
python experiments/unified/matrix/run_all.py . sweep
python experiments/unified/transfer/run_all.py . RAW checks
~~~

The matrix compares numerical results except timing and memory. The transfer check compares all 26 tables byte for byte. PLAN.md and P1.md are the locked research protocols in Chinese. The [model and external controls](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/reliability/README.md) have their own refit commands. All tests are retrospective. The file budget describes hypothetical missing versions. It gives no estimate of delivery failures.
