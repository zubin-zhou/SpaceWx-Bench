# Test a model on the warning comparison

How many **different storms** get a warning? At what cost in false hours? Table 5 compares services at the same validation allowance. Each can flag 127 distinct quiet targets out of 2,559 across both leads. The test data cover 104 events. The scorer keeps all model and alert choices fixed while removing the same bulletin files for both services.

## Verify a model and replay a shared outage

Choose **one** input source. Use Python 3.11 from the extracted starter or repository. Pick a new output folder outside the package. No command below downloads observations.

| Input | Command | Reference → example (storms / false hours) |
|---|---|---|
| Retrospective OMNI, included with NumPy 2.2.6 installed | python wxbench.py trial --omni --out ../demo | Bulletin 22 / 846 → 23 / 894 |
| Historical proxy, [154 registered files](../history/REBUILD.md) in ../inputs | python wxbench.py trial --source ../inputs --out ../proxy | History 38 / 1077 → 36 / 1818 |

For the proxy run, install **python -m pip install -r docs/requirements/proxy.txt** in the checkout or **python -m pip install -r requirements-proxy.txt** in the extracted starter. A missing or revised input stops the run. For a new model, reuse the prepared inputs with **python wxbench.py trial --study ../proxy/study --model my_model.py --out ../mine**. Use only trusted model files.

Open **verified.json**. The command scores a Python model, reverses 29,868 predictions and scores them again by CSV ID. Five result files must match. The proxy run also checks that losing the same files in at most four runs per year changes Bulletin versus History from 29 versus 38 to 28 versus 26. Find those file lists in four_run_minima and trace each affected storm in model/changes.csv. Keep the output private. For a single run or an external CSV, use [matched](#try-your-model-offline).

## Try your model offline

Use Python 3.11 and NumPy 2.2.6 in the starter or repository root. The folders after --out must be new. These examples use the **retrospective OMNI** probabilities and bulletin alternatives in the starter. They need no original observations.

~~~sh
python wxbench.py matched --omni --out ../reference_omni
python wxbench.py matched --omni --model analysis/warnings/example.py --out ../demo --stress
python wxbench.py matched --omni --csv ../demo/options.csv --out ../again --stress
~~~

The first run gives Bulletin 22 hits and 846 false hours. Probability has 21 hits and 744 hours. The default predictor reproduces Probability. The example gives 23 hits and 894 hours, illustrating why both quantities matter. The CSV command repeats the example with the same IDs. To prepare a blank submission use **python wxbench.py matched --omni --template --out ../blank_omni**. The first column of the model input is omni_p. Choose Bulletin or Probability as the comparator with --against.

The **historical proxy** uses different measurements, derived features, fallbacks and cutoffs. Reproduce its published outcomes offline below. To fit your own model against its four references, [prepare the original inputs](#prepare-private-inputs-once). The ID sets for the two feeds are disjoint. Keep results on different feeds separate.

## Explore the main result offline

~~~sh
python wxbench.py coverage
python wxbench.py tradeoff --out ../curve
~~~

The first command verifies the event totals using standard Python. Open **../curve/report.html** locally after the second command. Move the allowance to inspect paired test costs and event counts. Expand the event list to see which original hits persist with delayed inputs. The calculations use NumPy. All four result tables are CSV.

| File | Contents |
|---|---|
| comparisons.csv | History minus Bulletin at each of 231 allowances and four delay settings, with pointwise 95% intervals |
| windows.csv | Each service and test window, including hits with at least 24 and 48 hours of notice |
| events.csv | Notice hours at the main allowance. Zero means no hit. Original and current give the difference of two hit indicators. |
| bands.csv | The 95th percentile of the maximum absolute deviation from the observed difference over the whole sweep in 3,000 paired resamples |

The scorer takes nested prefixes on validation negatives from 25 through 255. It counts a negative target once even if both leads flag it. The horizontal cost axis uses the resulting test hours. No threshold is tuned on test cost. One circular block draw of 27-day segments per year supplies weights to **every** allowance, lead and model. Resample dates by onset for hits and by target for false hours. These related checks describe sensitivity on the observed dates.

[Daily hours](points/daily.csv) and [event notices](points/notices.csv) store each initial value, then only changes with increasing allowance. For lag 2 the last hourly bin begins two hours before issue. Lags 4 and 6 move the entire measurement window and the fallback inputs back two and four additional hours. Fixed holds the fitted rules and cutoffs unchanged. Adapted refits downstream training and calibration using correspondingly older inputs. The upstream training schedule and bulletin times stay fixed throughout.

## Check the effects of missing files

A separate file budget allows 33 missing issues in the first window and 27 in the second. The commands below vary how many runs those losses can occupy and check the value assigned to events.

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

## Rebuild the delay and allowance records

After preparing the study, use the reference environment in the [rebuild guide](../history/REBUILD.md) and one numerical thread. This also reconstructs the annual classifiers from the registered OMNI2 files. Omit --source for the original allowance sweep alone.

~~~sh
python analysis/warnings/build_points.py --study ../study --source ../inputs --out ../records
python wxbench.py tradeoff --records ../records --out ../newcurve
~~~

Compare notices.csv and daily.csv to [the shipped records](points/). Keep the study and predictions local.

## Replace the predictor on proxy measurements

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

The 29,868 IDs include validation and test alternatives. At each deadline the runner picks the newest surviving eligible version. If none survives it supplies the fallback for the selected feed. This includes 630 test calls without any eligible bulletin. Both leads must exist for each target, leaving 9,648 of 9,664 test calls. The scorer alternates leads and breaks ties by the registered hash until their validation union includes 127 of 2,559 negative targets. It freezes the rule before reading test labels. Test false hours can differ. Each storm requires an alert at least 12 hours before onset for an interval inside the event.

Read scores.csv, thresholds.csv and events.csv together. **changes.csv** shows both notice times on intact dates and under one common file list attaining the minimum event difference. Group by year, left, right and runs. Summing outage gives the corresponding annual minimum in endpoints.csv. In endpoints.csv the difference is right minus left. Files name one shared outage attaining the specified extreme. The solver replays each list against both services. Sum annual endpoints for the same metric and side. Add --stress to compare two runs, four runs and unrestricted runs under the same file budget. Keep manifest.json with your local predictions. Record any use of test outcomes.

The annual measurement classifier uses retrospective OMNI2 Kp up to 4 December of the preceding year. In 2026 this includes past 2025 targets. The common logistic fallback is fitted with 2023 labels and applied to the annual probabilities. The four ridge fits and the 2024 alert calibration stay fixed. The archive establishes target times and version identities, but it cannot verify delivery of all those OMNI editions by historical issue time. Treat this as a historical replay. See the [attribution notes](../../SOURCES.md).
