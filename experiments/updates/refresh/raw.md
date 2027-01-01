# Applying and evaluating a forecast

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Use the repository root or extracted kit. The three paths below have different requirements. For the [offline selection task](README.md) no provider archives or model weights are needed. It is possible to reconstruct the original tables even if a mutable upstream source becomes unavailable.

## Apply a released model to one history

Use CPython 3.11 on Windows or Linux x86-64. The CPU reader adds SciPy to the scoring environment. In a new environment run

~~~sh
python -m pip install --only-binary :all: --require-hashes --no-deps -r experiments/refresh/prediction.txt
python -IBS experiments/refresh/parameters.py models --year 2024 --fetch
python -B experiments/refresh/forecast.py example sample.csv --target 2024-01-04T00:00:00Z --view h48_24W
python -B experiments/refresh/forecast.py predict sample.csv --target 2024-01-04T00:00:00Z --view h48_24W --weights models --learner attention --out sample.json
~~~

The first example writes **invented quiet inputs** to illustrate the format. The result is a format test. Replace them with your own permissible inputs on that schedule. Use `check` in place of `example` to validate an existing CSV. Every time is the start of a UTC bin. Columns are `start_utc,Dst_nT,V_km_s,density_cm3,Bz_GSM_nT,Bt_nT`. Leave blank wind cells for missing observations and all cells for withheld channels. Every offered Dst must be present, as in the locked data. Source fill codes, unexpected timestamps, extra rows and unoffered values are errors.

A view `h48_24W` keeps everything from the old history and offers only wind in the new one. D adds Dst instead, B adds both. The other pairs are `h72_48` and `h72_24` with the same suffixes. `h72`, `h48`, `h24` and `all` denote three single histories and all three together. At issue `t` use bin starts `t−25` through `t−2`. For the example above the two histories begin at 23 UTC on 31 December and 23 UTC on 1 January. The issue is 3 January 00 UTC. The event window opens at that instant.

- Select `tree`, `linear` or `attention`. For the network, omitting `--seed` averages three predictions after back-transformation. `--seed` accepts 11, 37 or 71.
- The additional `--training intact` and `--training dispersed` fits apply to `h48_24W` only. They average predictions over the three masking seeds unless one is requested. The tree also accepts `--training flags`. These extra trees cover 1997–2026. Extra linear and attention models cover the nine calendar years overlapping the three MagNet segments only.
- Output order is Dst, Kp, probability of a new entry and probability of any disturbance. `nested` flags whether the fitted probabilities respect inclusion. They are left unmodified. Values are historical model outputs with no clipping of point forecasts.
- Python users can add `experiments/refresh` to their import path and call `forecast.Trained("models", 2024).predict(x, "h48_24W", "linear")`. Supply one or more examples of shape (batch, 5, 72). Positions correspond to `v−97` through `v−26` and the five CSV data columns. Mark missing and withheld values with NaN. The array API cannot verify the observation timestamps. Do not join data from later decisions.

The seven [parameter packs](../../support/companions/refresh/models) contain only numerical arrays and JSON receipts (175,927,032 bytes). [weights.json](weights.json) fixes their identities. The downloader never replaces an existing file. Omit `--year` for all years, and omit `--fetch` for verification only. The reader verifies the archive hash and loads arrays without pickle. After obtaining every pack, run

~~~sh
python -B experiments/refresh/check_forecast.py --weights models --out parameter-check
~~~

## Enter a new forecast model

Use [the annual entry guide](entry.md). This route requires pinned OMNI2 inputs. It allows an independent model to address the same four outcomes at any of the thirteen information sets. The scorer checks the complete roster and evaluates against all three main models. You can also run `python -B experiments/refresh/check_entrant.py interface.json` without any original data.

## Rebuild from provider records

Read [source terms and clocks](sources.md) first. Store the cache and the working directory outside the source tree and keep them private. The input inventory is 63 annual OMNI2 files `omni2_1963.dat` through `omni2_2025.dat`, the 6,552-hour `omni2_2026_Jan-Sep.dat` prefix and the public MagNet V1 file `private.zip`. The full source check uses 65 files totalling 295,509,276 bytes. No test-period MagNet index labels enter this study.

~~~sh
python -IBS experiments/refresh/cache.py cache
~~~

With `--fetch` the verifier also attempts to obtain missing historical objects over HTTPS. It requires the locked hashes and stamps. The prefix comes only from the exact [25 November 2026 edition](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/continuity/version.json) of the NASA annual object. Servers may replace old editions or change their delivery mechanism. An unavailable source or mismatch is a hard stop. Keep the reference offline kit for that case.

For **weight replay** install the scientific packages. We used CPython 3.11.14, NumPy 2.2.6, SciPy 1.15.3, scikit-learn 1.7.2, pandas 2.3.3 and threadpoolctl 3.6.0. Keep all original filenames.

~~~sh
python -m pip install --require-hashes --no-deps --only-binary :all: -r experiments/refresh/rebuild.txt
python -IBS experiments/refresh/parameters.py models --fetch
python -B experiments/refresh/research.py reissued --cache cache --weights models --audit
~~~

No deep learning framework is needed for this path. [restore.py](restore.py) retains original receipts in `source.json` and issues new receipts for the forecast bytes it computes. `reissued/summary/tables` contains the regenerated analysis. `reissued/audit` contains the independent original-level checks. `reissued/fidelity.json` records every array comparison, score deviations by task and policy differences. Input clocks, training masks and integer arrays must agree. On model replay, limits on native block losses are .003 nT, .0002 Kp, and .00008 for each Brier score. The last two allow twice the probability drift. Near ties can change a strict order test. Do not compare the hashes of recomputed neural outputs as a measure of skill.

For a **new fit**, supply an interpreter with compatible PyTorch and NumPy. Example on CPU with PyTorch available in the same environment

~~~sh
python -B experiments/refresh/research.py refitted --cache cache --fit --audit
~~~

For the original training configuration use a second interpreter via `--torch-bin PATH` (CPython 3.10.19, NumPy 1.26.4, PyTorch 2.4.1, HIP). Expose one permitted device, then pass `--device cuda`, and optionally `--pci BUS_ID` on HIP. Use a separate interpreter environment with no cross-version import path. The original experiments also ran independent seeds in parallel. The combined runner orders them sequentially. Neither accelerator reproducibility nor identical weights on a new fit is assumed. The fidelity output reports drift without imposing the frozen-model accuracy tolerance on refits.

The full study performs 52 annual fits per specification with different feature sets and separate seeds, then additional fits in restricted years. Allow several hours and several GB of private workspace. Steps log return status, time and log digests to `receipts`. On a trusted local run, `--resume` skips successful stages with the same study identity. Preserve completed results. If a failed stage already wrote a partial destination and cannot resume, restart in a new directory. A completed summary is never overwritten. No study command downloads data implicitly.
