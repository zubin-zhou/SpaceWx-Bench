# Review your predictions

[Start](../README.md) · [Script](../tools/diagnose.py) · [Forecast scoring](EVALUATION.md) · [Replay rules](REPLAY.md)

Use Python 3.11 and NumPy 2.2.6 on CPU. Each command writes to a new directory. Keep submissions and output folders private. The script uses the [frozen Starter ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/0bcb7770b4a810333e609bb7bc9543a3e8b816b8/kits/SpaceWx-Bench-Start.zip) and checks its SHA-256 before running any scorer. It leaves the ZIP intact.

## Start with one script

Save [diagnose.py](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/tools/diagnose.py) in a writable directory. From that directory run

~~~sh
python -m pip install numpy==2.2.6
python diagnose.py D7 --fetch --out storms
python diagnose.py D6 --out flux
~~~

Only `--fetch` enables the Starter download. To work offline, place the archive beside the script and run from there, or set `--kit PATH` to the ZIP. A checkout already includes the ZIP. From its root use `python tools/diagnose.py` instead of `python diagnose.py`. Use a fresh output path even after a failed run.

Open **report.html** in a browser. It works offline. Keep the folder together for the links to the underlying tables. **report.md** contains the same review. **diagnostics.json** records the results, input digest for a supplied model or CSV, script and ZIP hashes, Python and NumPy versions. Record your training data, seeds, package versions and model weights separately. The adapter hash only covers the supplied file.

## D7 and R1 · Which storms get a warning?

The example gives a 24-hour Brier loss of **0.044433** and **21 of 104** timely warnings at **756 false hours**. The default warning comparator is Bulletin with 22 storms and 837 hours. For a model that uses the measurement probability and Kp bulletin, try the Probability ridge comparator. Save the [example adapter](../analysis/warnings/example.py) as `my_model.py` or supply your own trusted Python file.

~~~sh
python diagnose.py D7 --model my_model.py --against Probability --out my_storms
~~~

The supplied example should yield **22 storms and 834 false hours**. Implement [candidates("D7")](REPLAY.md#try-your-own-python-model) with deterministic row-level predictions. The runner fits on training data and selects on validation. It reuses the predictor on ordinary calls and all eligible bulletin replacements. For a CSV workflow see [option submissions](../analysis/warnings/README.md#try-your-model-offline). A single ordinary test CSV cannot tell the scorer what to do when the first bulletin is missing.

1. **Forecast skill.** Read the paired interval against ridge on 4,840 primary calls. The warning comparator can differ. A probability score alone does not measure notice.
2. **Warning policy.** Compare only the two R1 rows for matched usage. On the 2,559 quiet validation targets, the 5% cap permits 127 distinct targets across both leads. D7 transferred uses Fusion thresholds and may exceed the cap. D7 calibrated uses your validation predictions and can leave some budget unused. R1 uses a shared fallback, calibrated thresholds and registered tie handling. Its two rows spend exactly 127 each. Test false hours can differ. Both D7 rows use the model's own missing-input predictions.
3. **Notice.** Read `notice.csv` for storms gained and lost at 12, 24 and 48 hours. Each row applies a minimum notice to the same service. See the linked event ledger for storm dates.
4. **File loss.** Read `outages.csv` for the range of entry minus reference hits per window. Both services lose the same files in at most two runs per window, with at most 5% of files missing. The file lists attaining the low and high endpoints can differ. The event ledger for changes describes the minimum. Neither endpoint estimates likelihood.

This is **retrospective OMNI**. For the historical Proxy comparison follow [the separate study](../analysis/warnings/README.md). When you choose Probability, the top report links to `comparison/`. The underlying `linked/warning/` retains the original Bulletin comparison. The linked scorer always supplies the same model predictions.

## D6 · Where does the forecast lose accuracy?

The default is persistence, with **12.068061 sfu MAE** against ridge at **11.316427 sfu**. To submit your own predictions, copy `flux/template.csv` to `my_flux.csv` and fill only the prediction column. Keep all 3,012 identifiers and timestamps. Reordering rows is allowed.

~~~sh
python diagnose.py D6 --csv my_flux.csv --out my_flux_review
~~~

- The primary interval compares the entry with ridge, keeping all three leads of a day together. The interval is conditional on the fitted models. No correction is made for screening multiple entries.
- `states.csv` splits requests using the **current value at issue** relative to the training labels [64, 165] sfu. There are 1,740 inside, 1,209 above, zero below and 63 missing. Empty groups have blank MAE. Compare each model on the same rows at 21, 45 and 69 hours. The table includes the issued bulletin and persistence as additional references.
- Train and freeze alternative models before comparing their reports. An error difference across groups alone cannot identify a physical cause. Changing the training history requires separate training data and a controlled experiment.

## Check the installation

From a checkout run `python tests/test_diagnostics.py -v`. The offline tests exercise the public example adapter, a shuffled D6 file, rejection of duplicate IDs and a corrupt ZIP, output protection and links to the scoring evidence. Existing paper commands and the Starter archive are unchanged.
