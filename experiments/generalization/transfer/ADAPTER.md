# Try a forecast without giving the scorer your code

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

The interface expects one estimate per scheduled use. It never imports participant code. Use CPython 3.11. Start from the extracted study in a clean directory.

```sh
python -IBS participate.py export B13 roster.csv
python -IBS external.py roster.csv my.csv
python -IBS participate.py score B13 my.csv scored
```

`external.py` uses only the Python standard library and the exported roster. Replace the middle line with your program. The example uses max and min depending on the sign of the past change. It should return 15,063 scheduled and scored uses, gain 0.49933612 sfu and first erasing counts 292 versus 250 on 4,574 complete files. Try N96, B01, N15 or N24 with new output names. Use one panel at a time.

## What to read

The roster is ordered by `decision_utc` and `step`. Process one deadline at a time. The three uses can refer to different target dates but share the current report. All flux inputs, estimates and the backup on this interface are in sfu. This differs from the internal half-unit representation.

| Column | Meaning |
|---|---|
| `panel`, `decision_utc`, `target_day`, `step` | Fixed key and deadline in UTC. Steps 1–3 start on the decision day for Belgium and on the next day for the US. |
| `available`, `file_id` | A usable pair, and the current bulletin identity when present. A digest is an identifier only. |
| `reading`, `forecast` | Current reported value and that step's forecast. Blank when the pair is unavailable. |
| `prior` | The same center's reading from the issue exactly `step` days earlier if available. A blank cannot be filled by looking ahead. |
| `backup` | Required common estimate when `available` is 0. On those rows both policies must tie. |

Append exactly one column named `estimate`. Use a finite decimal with up to six digits before and six after the point. Keep every original field, row and order, even for missing observations. Use UTF-8 without a byte-order mark. Preserve the sidecar source credit with each copy. Do not treat the index or identifier as a predictor. Keep the reference at the current reading if the pair is present.

## Why the time rule matters

The file is a historical test set. Later rows reveal later inputs. The scorer validates coverage, values, order, clocks and fallback equality, but it cannot certify the provenance of submitted predictions. An admissible system must make predictions using only information available by that deadline. The supplied example is row-local. Do not train on the held-out outcomes, normalize with future rows, infer labels from other dates or tune after scoring. If reporting a fitted model, freeze its training dates and the release evidence for each training outcome separately. The verification series in this package is for scoring.

## What is returned

`summary.json` contains the scheduled and scored counts, estimates, a missing-label envelope, file counts, and a threshold classification. `curve.csv` reports average gains at every count. Positive means smaller absolute error than the reading. `calendar` uses all scored rows. `complete` uses all three scored steps in one report, and includes the anonymous monthly comparison. `selective` can remove a subset of uses per lost file. `per_step` can select different files at each lead. These are different questions. The scorer tests a common backup with other predictions fixed. It does not simulate chronic gaps, retraining, or changes to later model state.

`run.py` exercises all five panels and 21 invalid submissions. These are project-run tests of an independent implementation, not adoption or outside validation.

Belgian fields come from [SIDC, RWC Belgium, Royal Observatory of Belgium](https://www.sidc.be/spaceweatherservices/managed/services/applications/archive/) and the [ROB forecast table](https://vo-tap.oma.be/tableinfo/sidc_f107_forecast.epn_core). Keep the [source conditions](SOURCES.md) with derived materials.
