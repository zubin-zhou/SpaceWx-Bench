# What changed the forecast?

Use Python 3.11 and NumPy 2.2.6 in the checkout, the extracted starter, or the paper source. From the root run

~~~sh
python analysis/audit.py matched
~~~

The offline check validates the manifest, recomputes the direct Dst and flux contrasts from block sums, reconstructs the three service intersections and verifies both sampled and exact outage frequencies. The results are conditional on the original test calendars. No model weights, row-level forecasts or third-party observations are required for this check.

| Question | Inputs to inspect | Expected result |
| --- | --- | --- |
| What does a later observation buy? | [D2 squared errors by block](results/d2_blocks.csv), [paired contrasts](results/d2_direct.csv) | Older LightGBM minus newer ridge gives +0.378 nT, with a 28-day interval of [−0.024, 0.747]. |
| Does the domain model beat ridge? | [Selections](results/d6_selection.csv), [loss sums](results/d6_blocks.csv), [seeds](results/d6_seeds.csv), [paired differences](results/d6_paired.csv) | Predicting changes gives 10.231 / 11.005 / 11.594 sfu for ridge / CNN–LSTM / LSTM. |
| Which storms change? | [Event sets](results/r1_threeway.csv), [notice](results/r1_timing.csv), [paired results](results/r1_pairs.csv), [reliability](results/r1_bins.csv) | Combined changes 35 of 104 detections against Always Native and 3 against Bulletin. Always_cal denotes Always Native. The strong subset uses peak Kp ≥ 7 and the same Kp ≥ 5 onset. |
| How often does an admissible interruption change the decision? | [Counts](results/r1_multiplicities.csv), [summary](results/r1_census.csv) | Among 94,797,086 permitted 2025 file sets, 92.77% yield positive utility differences against Always Native. Each set has equal weight. |
| Can I rebuild the measurement tasks? | [Receipts](results/rebuild_scores.csv), [directional checks](results/rebuild_panels.csv) | Match 251 inputs. Compare 4 panels and 3 primary scores to absolute tolerance 1e-9. |

## Rebuild both service comparisons from the full checkout

Choose a fresh output directory outside the checkout. The second command reconstructs inputs for each eligible option, replays witnesses, recomputes the distribution of margins by counting prefixes and verifies each aggregate file. Keep generated forecasts and event ledgers private.

~~~sh
python analysis/audit.py warnings --out ../warnings
python analysis/matched/replay.py ../warnings
~~~

The three services share a validation false alarm allowance. Unavailable bulletins trigger the same fallback for Bulletin and Combined. For the pooled utility differences, crediting c hours per timely detection gives 318 − 3c against Always Native and 57 − c against Bulletin. H counts timely detections, U uses a credit of 48 h. Both designs use the actual calendar breaks. The full-cap design requires exactly two runs, and the broader set allows up to two. The exact census independently checks the sampled frequencies. Results in r1_census.csv count equally weighted placements, not an observed outage process.

## Rebuild the provider tasks

Use the full checkout with the dependencies in [the access guide](https://github.com/zubin-zhou/SpaceWx-Bench/blob/1825db67b546115fdfe10dce16191e2a1356266f/docs/ACCESS.md). See [source terms](https://github.com/zubin-zhou/SpaceWx-Bench/blob/1825db67b546115fdfe10dce16191e2a1356266f/SOURCES.md) for attribution and redistribution. Retrieve Wind, OMNI2, Parker Solar Probe and Solar Orbiter inputs from their providers. Two preserved JPL Horizons tables are included. The example below uses Bash. Only the first command retrieves provider files.

~~~sh
python -B analysis/tools/benchmark.py fetch --tasks D1 D2 D3 --out ../raw
python -B analysis/primary/bench.py inputs --sources ../raw
python -B analysis/primary/bench.py prepare --sources ../raw --out ../calendars
python -B analysis/primary/bench.py example --tasks D1 D2 D3 --calendars ../calendars --out ../demo
for t in D1 D2 D3; do
  python -B analysis/primary/bench.py score "$t" --calendars ../calendars --csv "../demo/$t/calls.csv" --out "../scored-$t"
done
~~~

Use new directory names. The input check reports mismatches. If a provider revises a file, recover the registered edition or identify the affected task as unavailable. The 2026-12-19 Linux CPU check used an existing Python 3.11.14 environment with NumPy 2.2.6, pandas 2.3.3, SciPy 1.15.3, scikit-learn 1.7.2 and xarray 2024.11.0. It began with empty input and calendar directories. The first reduced source copy lacked two D3 verification files under experiments/support/companions/updates/forecasts/registered. Restoring seal.json and predictions.csv from the same revision and using a fresh calendar directory resolved the packaging error. The 249 provider files and two preserved tables all matched. The full checkout already contains both verification files. Acquisition took about 493 seconds and the successful rebuild and scoring took 273 seconds. Retained inputs, calendars and example outputs occupied about 175 MiB in total, excluding the checkout, runtime and temporary space.

## Inspect or refit the D6 comparison

The [model specification](BASELINE.md) documents the adaptation of [Luo et al.](https://doi.org/10.3390/pr10020262). Use the full checkout. For an optional independent refit, copy this folder to a fresh working location. Keep the original results for comparison. In Bash, from the checkout root, run

~~~sh
export REP="$PWD"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mkdir ../flux-work
cp analysis/matched/*.py analysis/matched/BASELINE.md ../flux-work/
cd ../flux-work
mkdir work
python -B prep6.py
python -B fit6.py cnn lstm ridge
python -B score6.py
python -B shift6.py
~~~

Use the scoring environment for preparation and scoring. Training used PyTorch 2.7.0+cu128 on CPU, Python 3.9.2 and NumPy 2.0.2. Each neural candidate used the same 500 batches per seed. Ridge is deterministic. Compare numerical summaries rather than file hashes of refits, which include runtimes. The p95 split and count above the training maximum are post-hoc diagnostics. Use draw.py with a new output folder and ReportLab to regenerate the figures for these comparisons.
