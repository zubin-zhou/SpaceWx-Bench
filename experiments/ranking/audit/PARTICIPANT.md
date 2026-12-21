# Replacing a submitted bulletin model

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Input consists of one eligible bulletin and the numerical fields for one target. The supplied input generator never opens the verification CSVs. An example program reads the feature file only. Scoring accepts a CSV of numbers, never a participant executable. Outcomes elsewhere in the public bundle are visible, so this is a test of compatibility and declared timing, not an enforcement mechanism for blind evaluation.

## Try a full round trip

Use the small kit in a short path and CPython 3.11. All commands here need only the standard library. Run a new trial in a fresh directory, with distinct submission and output names.

~~~sh
python -IBS audit/participant.py prepare data/inputs.zip views.csv
python -IBS audit/example.py views.csv mine.csv
python -IBS audit/participant.py score data/inputs.zip mine.csv result
python -IBS joint/enter.py result/iem_2023-25.json reverse
~~~

The first step writes 7,409 eligible version and target pairs. The transform rounds Kp to whole units and probability to steps of ten percentage points. The scorer keeps 2,738 scheduled decisions, including fallback days on which there is no eligible row. The last command reads the full set of loss states in the general joint interface. It reports the individual budgets. See `result/scores.csv` for the shared budgets.

| Archive, period | Input rows | Scheduled days | With final slot minus without, Kp MAE | Brier change | Joint cost with original / rounded fields |
| --- | ---: | ---: | ---: | ---: | ---: |
| IEM 2023–25 | 2,991 | 1,096 | +0.003916 | −0.000055 | 4 / 4 |
| IEM 2026 through September | 1,075 | 273 | −0.001068 | −0.002491 | 7 / 8 |
| NCEI 2023–25 | 2,256 | 1,096 | +0.003193 | −0.000176 | 6 / 4 |
| NCEI 2026 through September | 1,087 | 273 | −0.004121 | −0.002491 | 7 / 8 |

The signed comparison uses the same transformation in **both** arms. It is the effect of admitting the last slot with that transformation. These costs illustrate how to use an interface, not improvements in prediction skill. Repeat the middle steps using `--mode copy` or `--mode constant` at the end of the example command. Copying must recover the original panel. The constant Kp 2 and 5% prediction gives four nominal ties. A tie has no strict sign to reverse.

## Change one function

Copy [example.py](example.py) to a path of your choice and replace `predict(kp, chance, mode)`. The argument `kp` holds eight integers in thirds, ordered by UTC bin start. An integer 15 represents Kp 5. The argument `chance` is an integer percentage. Return eight integers in 0–27 and one in 0–100. The example uses no training. A fitted model would require its own time-ordered train and validation manifest and fitted-state hashes. Do not select parameters on these public scores.

Keep the six key fields `archive,target_date,decision_utc,slot_utc,file_sha256,available_utc` and the exact CSV header. The third field is the 12:35 UTC decision on the preceding day. The fourth identifies the nominal slot. The last records the effective clock including the minute convention. Empty, repeated, added, malformed and out-of-roster keys fail. There is one output for each possible eligible version. Order may change. The default when no candidate is available is fixed.

This adapter assumes that a prediction uses only its candidate file and fixed state. If the model reads several files jointly, compute the complete predictions for every feasible subset and use the [general interface](../../warnings/joint/METHOD.md) instead. An online model affected by delayed feedback needs a sequential replay. File clocks do not become independent by assigning them extra identifiers.

## Understand the status

The exact two-column dynamic program drops dominated gain pairs at each file cost. By default it searches through 12 misses. Use `--limit 20` after the output directory to extend this search. A failure through a finite limit has its own status. Only an exhausted search or an individually impossible reversal warrants an impossibility claim. Each joint witness lists file identifiers. Delaying them by three hours suffices under the declared clocks.

The included identity and rounded controls are checked against separate optimization proofs. [exercise.py](exercise.py) also checks 18 rejection cases and 327 exhaustive small-instance comparisons. These tests are author-run. For the six-task interfaces see the D6 rolling tutorial and the [shared-label calculator](../../updates/fractions/CERTIFICATE.md).
