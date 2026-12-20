# Compare a new warning model with Table 5

Use **matched** for proxy observations, the shared fallback and exactly 127 distinct negative validation targets per service. **coverage** checks the published comparison without fitting. **storm** has a separate retrospective clock and a strict threshold.

## Start with the released records

These two checks need only Python 3.11 and NumPy 2.2.6. Run from the extracted starter or repository root. Use fresh output names.

~~~sh
python analysis/warnings/stress.py --out ../bounds.csv
python analysis/warnings/decision.py --out ../choices
~~~

**stress.py** recomputes the History minus Bulletin bounds on the original dates and 999 paired circular resamples of 27-day blocks. It holds the annual file caps at 33 and 27. Every draw uses one common loss pattern per year, including on repeated dates. It verifies the two-run results against the original release before relaxing the run cap. The number of draws with a strictly positive minimum measures date sensitivity. It does not estimate an outage rate.

| Maximum runs per year | Event margin | Strictly positive / 999 | Utility margin at 48 h | Strictly positive / 999 |
|---|---|---:|---|---:|
| 2 | +1 to +12 | 199 | +93 to +627 | 298 |
| 4 | −2 to +13 | 0 | −75 to +714 | 4 |
| Unrestricted | −8 to +13 | 0 | −474 to +867 | 0 |

**decision.py** compares the four proxy services with silence on intact dates. A hit earns c hours of credit and each alerted negative interval costs three hours. With equal weights, silence and History tie at 1077/38 hours per hit. At 48 hours per ordinary hit, valuing each Kp ≥ 7 event at 10.25 times that amount ties History and Bulletin. The crossover comes from one lost intense event among ten. See choices.csv for annual counts and envelope.csv for the optimal intervals. Boundary ties count for both services. These are illustrative values for the observed events.

## Prepare private inputs once

Obtain the [registered editions](../history/data/input_manifest.csv) following the [source and version guide](../history/REBUILD.md). Keep the 16 OMNI files and 138 monthly responses in one private folder. The same folder works for all entrants. The public ZIP omits those observations and individual proxy predictions. Use Python 3.11, NumPy 2.2.6, pandas 2.3.3, SciPy 1.15.3 and scikit-learn 1.7.2. If you completed the history prepare step, reuse that directory.

~~~sh
python analysis/history/rebuild.py prepare --source ../inputs --out ../study
python wxbench.py matched --study ../study --out ../reference --stress
~~~

The runner rebuilds only the required ridge and fallback fits. It checks all four services against the released events and scores. A separate fit of the neural networks is unnecessary. Local archival checks may use --archive with the pinned private reference file in place of --study. That shortcut supports the three default features only.

| Service | Events out of 104 | False hours | Hits at 48 h | Brier |
|---|---:|---:|---:|---:|
| Bulletin | 29 | 1,089 | 13 | 0.044683 |
| Probability | 24 | 984 | 10 | 0.044769 |
| History | 38 | 1,077 | 13 | 0.045184 |
| Both | 30 | 936 | 11 | 0.045269 |

## Replace the predictor

~~~sh
python wxbench.py matched --study ../study --model analysis/warnings/example.py --against History --out ../example
python wxbench.py matched --study ../study --history --out ../with_history
~~~

The default ridge uses the measurement probability, forecast Kp in integer thirds and lead in hours. It should recover Probability. With --history it also sees 48 summary columns and should recover Both. To fit History alone, select columns 1 onward with --history. The [example](example.py) uses a smoothed Kp frequency and a fixed blend. It yields 36 hits and 1,818 false hours. It demonstrates the interface and was not selected to improve the score.

Use only trusted model files. Implement candidates("D7") returning a dictionary of training functions. Each receives a partition with x, columns, issue, target, y and weight. Return a function that maps a batch without labels to one finite probability per row. Missing Kp on scheduled calls is NaN. The runner selects by Brier loss on all 5,312 validation calls, then applies the selected predictor to all eligible versions. Use only the current row's available inputs for each prediction. Multiple rows for one target may have different deadlines.

## Use another language

~~~sh
python wxbench.py matched --study ../study --template --out ../blank
python wxbench.py matched --study ../study --csv ../example/options.csv --against History --out ../check
~~~

The first command writes 5,816 labelled training calls, queries.csv and a blank options.csv. Fit on train.csv. Each query identifies a split, issue and target UTC, lead, rank, file, Kp in thirds and proxy probability. Return exactly one row per ID with the header **id,p**. The second command checks the Python example's output. Substitute your completed file to score it. Missing, repeated, unknown and invalid entries fail validation.

## How to interpret the result

The 29,868 IDs include validation and test alternatives. At each deadline the runner picks the newest surviving eligible version. If none survives it supplies the common proxy fallback. This includes 630 test calls without any eligible bulletin. Both leads must exist for each target, leaving 9,648 of 9,664 test calls. The scorer alternates leads and breaks ties by the registered hash until their validation union includes 127 of 2,559 negative targets. It freezes the rule before reading test labels. Test false hours can differ. Each storm requires an alert at least 12 hours before onset for an interval inside the event.

Read scores.csv, thresholds.csv and events.csv together. In endpoints.csv the difference is right minus left. Files name one shared outage attaining the specified extreme. The solver replays each list against both services. Sum annual endpoints for the same metric and side. Add --stress to compare two runs, four runs and unrestricted runs under the same file budget. Keep manifest.json with your local predictions. Record any use of test outcomes.

The annual measurement classifier uses retrospective OMNI2 Kp up to 4 December of the preceding year. In 2026 this includes past 2025 targets. The common logistic fallback is fitted with 2023 labels and applied to the annual probabilities. The four ridge fits and the 2024 alert calibration stay fixed. The archive establishes target times and version identities, but it cannot verify delivery of all those OMNI editions by historical issue time. Treat this as a historical replay. See the [attribution notes](../../SOURCES.md).
