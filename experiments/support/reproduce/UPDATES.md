# Reproduce the forecast update study

Use a fresh checkout of [SpaceWx-Bench](https://github.com/ZubinZhou/SpaceWx-Bench) and run these commands from its root. Keep all downloaded observations, mailboxes and intermediary joins private and outside version control. Use short paths on Windows. Each experiment writes a **new** directory. Earlier results stay intact. The [study guide](../../../docs/UPDATES.md) defines the clocks, data splits and losses. The [source guide](../../../docs/UPDATE-SOURCES.md) lists attribution and source restrictions. [Earlier single-lead checks](VERIFY.md) have separate schedules.

| Goal | Inputs beyond this checkout | Expected check |
|---|---|---|
| See one complete score | Python standard library | 273 days, 39 changed probabilities |
| Test archived decisions and your own entries | Deadline ZIP or corresponding source and results | [Step-by-step examples](PORTABLE.md) |
| Regenerate 108 tables | CPU environment and small reference subset | Bulletin experiments and annual combinations |
| Regenerate 156 tables | Full reference, core replay, paired feeds and Australian mail archive | 172,950 result rows plus scope and digest checks |
| Fit the 51 full years and 2026 D2 extension | Annual OMNI2 records and CPU environment | 468 year, task and lead fits and 611 annual rules |
| Recreate the figures and tables | Public results, plotting environment and optional manuscript ZIP | Seven figures, 28 tables, 242 rows |

The complete replay includes the 108 tables of the smaller run. Several studies share predictions, targets or underlying measurements. Table counts describe verification coverage.

## One result with the standard library

```sh
python -IBS reproduce/schedules.py --check
python -IBS reproduce/bulletins.py --task D5 --period 2026 --out .replay/flare
```

With five minutes of grace the change in the full Brier score is about −0.00277. See `.replay/flare/decisions.csv` for source changes without numerical changes. The decision ledger and labels are for evaluation. Restrict models to the declared historical input windows. For a small learning problem see [dated examples](PORTABLE.md#try-a-chronological-prediction-problem).

## Prepare the CPU environment

Use CPython 3.11, tested with 3.11.14. Use an isolated environment. These examples assume `python` points to its executable. Install one wheel lock, choosing `win64` on Windows x64 or `linux64` on Linux x86-64. No GPU or PyTorch is needed to evaluate stored neural forecasts.

```sh
python -m pip install --require-hashes --only-binary=:all: -r reproduce/wheels/requirements-c2-linux64.lock
```

### Reference files and the smaller replay

```sh
python -IBS reproduce/get_updates.py .replay/reference --bulletins
python -B reproduce/verify_updates.py --reference .replay/reference --out .replay/small
```

The first command downloads missing public results under `main/companions/updates`. It uses the [inventory](../benchmark/update-results.json) in this checkout for byte counts and SHA-256. Existing incorrect files stop the command. To read a particular published version, add `--revision` and the full 40-character materials commit. With `--check` the program only verifies local files. For a mounted copy of the materials branch, pass `companions/updates` as `--reference` directly. `--section outputs` alone is enough to rebuild paper tables.

The second command is offline. It uses the frozen numerical panels, selected forecasts and sufficient statistics. It rebuilds the compared tables and runs independent arithmetic checks. Inspect `.replay/small/report.json` for `status`, `omitted_groups`, byte agreement, numerical differences and script times. Each run also keeps logs and component checks. The [ZIP guide](PORTABLE.md) starts from an extracted subset with the same results. Build that ZIP with `python -IBS reproduce/pack_deadlines.py --reference .replay/reference --out .replay/SpaceWx-Bench-Deadlines.zip`. The ZIP is a convenience copy. Its internal checksum list detects changes after extraction.

### Full historical replay

Obtain the 42 forecast files, 156 reference outputs and 69 supporting checks, totaling 186,320,009 bytes. Then prepare the underlying records. The following commands may download files. Reuse a completed [calendar and historical replay](VERIFY.md) to skip the second command. The underlying replay fits its own earlier studies even when this study uses frozen forecasts.

```sh
python -IBS reproduce/get_updates.py .replay/reference
python -B reproduce/replay_paper.py --run .replay/audit
python -IBS experiments/continuity/cache.py .replay/extra
python -B experiments/dispatch/replay.py --download --cache .replay/mail --reference .replay/reference --out .replay/ap-check
python -B experiments/streams/replay.py --download --reference .replay/reference --magnet .replay/magnet --kyoto .replay/kyoto --omni .replay/audit/inputs/early --omni .replay/audit/calendar/dst-grid/source/omni --out .replay/feed-check
```

* The core run must contain `calendar`. Use `--cache` to specify the core `inputs` folder when stored elsewhere. That folder contains `decision` (1963–84), `early` (1985–2009), `wind`, `spacecraft` and `expected`. Use `--expected` for a separate earlier reference tree. `--kit` accepts a different path to the byte-locked fixed ZIP. Use the 2011–25 annual files from `calendar/dst-grid/source/omni`. The third command retrieves the 2010 file and only the locked [2026 January–September prefix](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/continuity/version.json), both needed in `--continuity-extra`. It rejects a changed release. For an existing 2010 file and prefix, use their directory directly.
* If the 25 November 2026 edition is no longer available, obtain 2010 alone with `python -IBS experiments/continuity/cache.py .replay/extra --year 2010` and add `--through-2025` to the combined check below. All 156 tables are still reconstructed, including the later annual scores from public sufficient statistics and the probability tables from sealed forecasts. Raw auditing and any requested annual refit then stop at 2025. The 2026 probability base fits are also skipped. Report this scope explicitly. The program never silently substitutes a newer file.
* The standalone Ap run retrieves and checks 203 ASWFC months. Existing split caches can use the output directory of `experiments/dispatch/history.py` as `--ap-cache` and the directory holding `later.zip` from `experiments/dispatch/fetch.py` as `--ap-split`. No individual Australian predictions are in the portable release.
* The paired-feed run uses both [MagNet V1](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/coverage/magnet/README.md) archives, locked OMNI2 files and WDC Kyoto final Dst records. It checks training versions, feed-specific missingness, model outputs and the submitted-service interface. Keep the two `--omni` options in the standalone command. For the joint command the core paths are inferred, unless overridden.
* The two standalone runs can use a full reference without the earlier replay. In that case point `--omni` at a new cache and let `--download` acquire the required historical years. Omit `--download` to use completed local inputs only. If the provider changed the bytes, recover the pinned version or report the missing scope. Do not replace an unverified year with a recent estimate.

Run the combined check offline.

```sh
python -B reproduce/verify_updates.py --reference .replay/reference --legacy .replay/audit --ap-cache .replay/mail --magnet .replay/magnet --kyoto .replay/kyoto --continuity-extra .replay/extra --require-all --out .replay/checked
```

The legacy flag adds the registered forecasts, rolling panels, mixtures, Kp deadlines, exceedance forecasts and neural replay (27 tables) and the entry warning check (5). The paired feeds add 11, and the daily Ap archive adds 5. Without `--legacy`, use `--entry-cache` to select the five warning tables separately. It expects `decision`, `early` and `omni` subdirectories containing the tested years. This optional case requires the full reference. Omit `--require-all` for a partial run and read the omissions before quoting the outcome.

The combined run compares schemas, row order, nonnumeric cells and numeric values. Every absolute difference must be below 10⁻¹⁰. The separately rebuilt follow-up groups require exact bytes. `byte_identical` and `largest_absolute_difference` report what actually matched. The full run tests 27 templates against submission interfaces. Negative checks cover time keys, archives, number syntax, omitted forecasts, and late inputs. They cannot verify how an external entrant trained a model.

### Train again

Add `--refit` and choose another output directory. In the smaller workflow this refits the bulletin CPU models while retaining the frozen annual summaries. In the full workflow it refits the registered, rolling, threshold and paired-feed CPU models as well. Entry calibration uses fixed validation years. Annual refitting reuses this run's original 26 fitted years, fits the other 25 full years plus the partial 2026 period, learns the annual weights and reconstructs all three annual tables under `annual-refit`. The main scoring pass always also verifies the published sufficient statistics. Add `--annual-jobs 2` to fit the two added ranges concurrently. For the [Kp probability transfer](../../replication/README.md) the full refit also reconstructs both base fits on the later inputs and checks all 39,024 forecast rows. Neural retraining is separate.

To isolate the within-year experiment, use the following in the source checkout. This fits all 468 folds including nine for 2026. Use `--through-2025` for 459 complete-year fits. Supply the same additional raw directory as above.

```sh
python -B reproduce/refit_years.py --cache .replay/audit/inputs --recent .replay/audit/calendar/dst-grid/source/omni --extra .replay/extra --jobs 2 --out .replay/years
```

This command needs the source inputs, without a separate results download. It checks uncompressed forecast digests, chronology, training records, the aggregate rules and all three table hashes against the inventory. The independently implemented raw checker reconstructs 558,816 hours and 1,353,540 within-year keys (552,264 hours and 1,334,025 keys through 2025). `check.json` covers the raw audit and direct outcome arithmetic. Numerical libraries and hardware can affect exact refits. Report any such differences and the environment. A successful replay of the published forecasts is weaker evidence than a refit.

### Optional network training

The [network protocol](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/epochs/neural.md) covers nine outputs and three seeds for each of eight configurations in 26 years. The public release contains predictions and fit records. The default replay checks those outputs and model inputs. A separate [checkpoint audit](../companions/updates/checks/checkpoints.json) reran inference for 624 local training runs with a second CPU implementation. Model weights are unnecessary for public rescoring.

Use a separate compatible PyTorch environment for training. The archived run used PyTorch 2.4.1 on HIP with NumPy 1.26.4. The CPU scoring lock alone does not install this runtime. Below `TRAIN` denotes the training environment's Python executable, with the scientific libraries required by `epochs/fit.py`. The default training device is CPU. To use an accelerator, expose one visible device, request `--device cuda` and on HIP use `--pci` to check its physical identity. Keep the methods, random seeds and training budget unchanged. Use `--smoke --era recent --year 2023 --method conv24` for a short shape check with no reportable fit.

```sh
TRAIN -B experiments/epochs/neural.py --cache .replay/audit/inputs/decision --history .replay/audit/inputs/early --recent .replay/audit/calendar/dst-grid/source/omni --out .replay/models
TRAIN -B experiments/epochs/pack_neural.py .replay/models .replay/network
TRAIN -B experiments/epochs/check_weights.py --cache .replay/audit/inputs/decision --history .replay/audit/inputs/early --recent .replay/audit/calendar/dst-grid/source/omni --network .replay/network --models .replay/models --out .replay/checkpoints.json
python -B experiments/epochs/score_neural.py --cache .replay/audit/inputs/decision --history .replay/audit/inputs/early --recent .replay/audit/calendar/dst-grid/source/omni --out .replay/checked/primary/forecasts/rolling --network .replay/network --tables .replay/network-scores
python -B experiments/epochs/audit_neural.py --cache .replay/audit/inputs/decision --history .replay/audit/inputs/early --recent .replay/audit/calendar/dst-grid/source/omni --out .replay/checked/primary/forecasts/rolling --network .replay/network --tables .replay/network-scores
```

The `--out` argument of the last two programs points to the existing tabular forecasts. Use `--tables` for the scores. Use only your own trusted checkpoints with `check_weights.py`. All training is independent of subsequent test losses. A new hardware run can produce different fitted weights. Report every method and seed.

## Enter a new forecast

The [task catalog](../benchmark/update-tasks.json) records units, columns, clocks, key counts and digests. Generate empty templates without loading any outcomes. For the Kp combination task use [the standard-library example](PORTABLE.md#combine-a-model-with-a-bulletin-at-24-48-and-72-hours) and a complete submission under `combine/Kp5`.

```sh
python -IBS reproduce/schedules.py --list
python -IBS reproduce/schedules.py --template registered/Dst --out .replay/dst.csv
python -IBS reproduce/schedules.py --template rolling/recent/entry --out .replay/entry.csv
```

Fill `prediction` and remove abstained rows. In these two examples the registered target is the start of an hour and the entry target is the start of a 24-hour window. Entry lead runs to the end of that window. A 24-hour entry prediction therefore starts at issue time. Report the maximum possible advance warning separately from observed warning times.

```sh
python -B experiments/revision/submit.py --task Dst --run .replay/checked/primary/registered-private --a .replay/dst.csv --fallback current --out .replay/dst.json
python -B experiments/epochs/submit.py --task entry --era recent --source .replay/audit/calendar/dst-grid/source/omni --forecasts .replay/checked/primary/forecasts/rolling --submission .replay/entry.csv --reference strict --fallback native --out .replay/entry.json
```

Read the aligned and per-lead results separately. The scorer cannot tell whether a submitted prediction used information released later. A legitimate result needs documented training years, label versions, model selection and input cutoffs. The [portable examples](PORTABLE.md) cover other submission formats including joint files, daily probabilities and policy weights.

## Check the manuscript

```sh
python -IBS reproduce/update_tables.py .replay/checked/outputs --out .replay/tables --paper SpaceWx-Bench-KDD-2027-Overleaf.zip
```

Supply the update manuscript ZIP for the exact comparison of each generated table and its inclusion in `main.tex`. Alternatively, rebuild from `.replay/reference/outputs`, or omit `--paper` to generate only. The older checker uses the archived single-lead report.

Use a separate plotting environment. Choose CPython 3.11 on Linux x86-64 or CPython 3.9 on Windows x64 for the supplied wheel hashes. These dependencies differ from the CPU scoring lock.

```sh
python -m pip install --require-hashes --only-binary=:all: -r reproduce/wheels/update-plots.lock
python -B reproduce/update_figures.py .replay/reference .replay/figures
```

The figure script reads the full published companion including the registered Dst forecasts. Each PDF has a manifest entry with its SHA-256 and input tables. Graphics libraries can serialize the same geometry differently. Compare rendered pages as well as file hashes. The paper source is at ZIP root. Compile `main.tex` with pdfLaTeX until references settle. The author block must be completed for a real submission.

## Recreate the bulletin and verification panels

The 108- and 156-table paths start from published numerical source panels. For a separate test, rebuild them from the archives indicated in the [source guide](../../../docs/UPDATE-SOURCES.md). This optional step is much larger in request count. The first run needs network access and each provider's content to remain recoverable. Respect access limits. Use the locked date ranges and skip retrieval if the original caches are already available.

```sh
python -B reproduce/rebuild_archives.py --reference .replay/reference --cache .replay/raw --download --out .replay/source-run
python -B reproduce/rebuild_archives.py --reference .replay/reference --cache .replay/raw --out .replay/source-repeat
```

The second command is offline. It checks 28 files, including 23 CSVs, against the source tree and five additional receipts against the inventory. Read `report.json` and the step logs. The reference supplies the archived evening directory listing. A new listing can show different availability. The later GFZ file can grow. Use only the byte-verified prefix for the closed target dates. Missing or revised provider data may prevent the optional rerun. Do not infer that an absent archive entry was never issued.

Use `--source NAME=DIR` if a cache below already exists at another path. Repeat the argument for multiple overrides. The ASWFC archive is used locally as part of source collection. Published Ap projections contain US reports and GFZ fields only. Use the two Ap cache flags in the full workflow to reuse `history` and `dispatch`.

| Cache name | Contents |
|---|---|
| `kp-early` and `kp-later` | NCEI three-day bulletins, timestamp records and GFZ Kp |
| `iem`, `old-iem`, `editions` | IEM packages for recent and earlier DAYTDF, and for DAYPRE and DAYDSF |
| `dgd` | Fifteen quarterly SWPC estimated-index files with metadata |
| `flares` and `old-flares` | GOES peak catalogs and SWPC edited-event files, including uncertain or empty days |
| `history` and `dispatch` | Earlier RSGA archive, annual GFZ files and monthly mail, plus the later daily products and mail |
| `geomagnetic` | Dated evening geomagnetic reports in the fixed 1,371-slot audit |
| `outlook` | WMO FXXX05 weekly outlooks from 205 IEM messages |

The numerical files and retrieval code are separate. A replay checks the known archive. It cannot show what a user received in real time. To compare a new version, create a separate dated release with its own forecasts, training evidence and evaluation. Keep existing test sets fixed.
