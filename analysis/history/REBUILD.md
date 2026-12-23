# Rebuilding the history study

Start at the root of the extracted package. Keep generated work directories outside Git. Use normal Python with assertions enabled and run only in a trusted environment. All commands below work on local inputs.

## Recreate the interaction statistics

Python 3.11 with NumPy 2.2.6 suffices, including in a paper-only source distribution.

~~~sh
python analysis/history/rebuild.py interactions --out paired
~~~

This recreates the 2,000-draw reference intervals and all 39 rows of [the sensitivity table](data/interaction.csv). It draws the same block multiplicities for all four losses within a panel, stratified by year. Each of three spans uses 20,000 draws. For D3 the unit is instead a complete orbit within a direction. These rows repeat the same calculation across spans.

[Block sums](data/block_sums.csv) use a and b for ridge and LightGBM on the smaller input set, c and d for the same models on the larger one. Divide by support before taking the square root for RMSE. D3 first averages squared error within orbits and weights those means equally. A gain is smaller-input loss minus larger-input loss. Interactions use tree gain minus ridge gain. Tests center the bootstrap differences at their resampled mean, then apply Holm across 13 panels. No pooling across metrics is involved.

## Recreate D7 and R1 from source editions

Use the full repository or corresponding starter with **analysis/primary/bridge.py**. The paper source alone lacks the calendar loaders and certification code. You can point each of the last three commands at another copy with **--repo PATH**.

**1. Obtain authorized copies.** The study adds a separate set of 108 files beyond the ordinary development kit. [The manifest](data/input_manifest.csv) gives URLs, filenames, expected raw byte lengths and SHA-256 digests. Place files directly in a single local folder named inputs. Review the upstream terms before acquiring data. The rebuild scripts use local inputs. From a current starter or checkout, run `python wxbench.py proxy --source ../inputs --audit ../inventory.json` for an offline check. Add **--fetch** and use a new audit path to request missing copies. No files are replaced. The checks below also work with manually obtained copies.

- Use the 2011–2025 annual OMNI2 files and the registered January–September 2026 prefix. For a longer 2026 file, retain the first 6,552 hourly records in a separate file named as in the manifest. Preserve the bytes and line endings. Only an exact digest passes.
- The 92 monthly ISWA responses cover December 2022 through September 2026. The first character identifies magnetic field (m) or plasma (p). Store each CSV response with gzip compression. Hashing uses decompressed bytes. Both feeds use the registered OMNI2 Dst column, provisional in the replay period. Use a fresh study folder.
- Check the files before fitting anything. If the provider has revised a response, recover the matching edition from an authorized archive or report the affected comparison as unavailable. Do not replace the registered digest.

~~~sh
python analysis/history/rebuild.py inputs --source inputs
~~~

**2. Prepare observations and the calendar.** Use Python 3.11.14, NumPy 2.2.6, pandas 2.3.3, SciPy 1.15.3 and scikit-learn 1.7.2. Choose a new work directory.

~~~sh
python analysis/history/rebuild.py prepare --source inputs --out study
~~~

The script checks the split, extracts local inputs and retains all 5,816 training, 5,312 validation and 9,664 test calls. At issue hour u the sequence uses u−25 through u−2. The proxy requires at least 30 valid minutes per hourly field. Identical duplicate minutes count once. Conflicts are omitted before aggregation. See [coverage](data/coverage.csv) and the [monthly inventory](data/inventory.csv).

Eight annual and lead-specific classifiers use 11 years of eligible OMNI history, with a 5 December cutoff in the preceding year. [Model settings](data/annual_model.json) and [fit checks](data/annual.csv) identify these controls. The script checks all registered measurement probabilities against D7, computes the proxy probabilities with the same classifiers, and prepares the 29,868 bulletin options. No test labels enter candidate selection.

**3. Fit and seal.** The archived downstream fits used CPU Python 3.9.2, NumPy 2.0.2, PyTorch 2.7.0 and LightGBM 4.6.0. Use a separate fitting environment. Keep the whole prepare directory together when changing environments. A fresh run is required for this step.

~~~sh
python analysis/history/rebuild.py fit --work study
~~~

The ridge and tree predictors use window summaries. A causal temporal convolutional network consumes the sequence and averages predictions across seeds 17, 43 and 101. Channels include Dst, speed, density, Bz, total field, southward field, speed × southward field and a density × speed² proxy. [Candidate scores](data/fits.csv) record three validation choices per arm. The predictor with the lowest validation Brier loss over both leads is applied to the ordered bulletin options. The fit step seals predictions before evaluation.

**4. Score and certify.** Return to Python 3.11.14 and NumPy 2.2.6. The scorer checks the seals, reads the test outcomes and compares its results with the distributed tables. Numeric library or platform changes may alter a tied threshold. Investigate a mismatch before reporting a reproduction.

~~~sh
python analysis/history/rebuild.py score --work study
~~~

See study/results for comparisons and study/run for the saved model and forecast arrays. Keep both private. This route uses the ordinary calendar, the product-specific shared fallback and a newly calibrated joint 5% allowance. For AQ and Q1 the parameters and cutoffs stay frozen. The solver independently replays both ends of every range. The earlier 11-service comparison has a separate workflow under experiments/unified/stability in the full repository.

**Scope of verification.** The released arithmetic check and the block reanalysis run without raw observations. The fitting scripts adapt the study implementation to a user-supplied source directory. The reference tables came from the frozen study run. Rebuilding the forecasts requires the exact registered inputs and a compatible numerical stack. Historical timestamps establish the replay schedule. Actual reception times remain unknown.
