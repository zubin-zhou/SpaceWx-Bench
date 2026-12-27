# D2 data access and fitting

These procedures use disjoint issues from two historical four-year windows. The uncertainty calculations are conditional on the fitted services. The source archive and the dates are shared with prior exploration. A CPU reimplementation or a new seed is a verification step, never a new holdout period.

## Choose a level

| Goal | Input required | What remains unknown |
|---|---|---|
| Recreate the paper comparisons | This kit, CPython 3.11 and NumPy 2.2.6 | The aggregates cannot score a new set of case forecasts |
| Issue a released TCN for one year | Its matching annual OMNI2 file and the previous one, plus the released parameter files and scaling | It does not retrain a TCN or reproduce a tree |
| Refit any of the controlled learners | Thirteen matching annual files per fold, including the target year | Numerical training results may vary by hardware |
| Evaluate a new D2 learner | Locally obtained source files, a separately sealed model and the matched target calendar | Public outcomes cannot guarantee an unseen test |

Use [source instructions](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/experiments/updates/refresh/raw.md), [provider terms](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/experiments/updates/refresh/sources.md) and [annual digests](years.json). Use the files named `omni2_YYYY.dat` in a local directory called `raw` below. No download occurs in these programs. Do not redistribute observations or substitute a later revision and call it the same run. In the absence of matching bytes use the aggregate path. The calendar digest file covers related experiments as well. This study reads only 1993–96 and 2022–25 folds and their training history. D3 has a different geometry and outcome protocol. See the [task access matrix](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/experiments/decisions/START.md).

## Issue forecasts from saved TCN parameters

Use the training environment for this route. The checked stack was CPython 3.10.19, NumPy 1.26.4, PyTorch 2.4.1 and scikit-learn 1.7.2 on Linux. The CPU route needs no GPU or scikit-learn. For the 2025 fold only, supply the 2024 and 2025 files. Run from the directory of this document.

~~~sh
python -B reissue.py raw 2025 --receipt check-2025.json
~~~

Five TCN views times three seeds use the same archived fold. The program verifies input hashes and training normalization, emits a forecast digest for every requested year and only then grades the event probabilities. It compares scores for every block, event and visible-day stratum to the released tables. Reproducing all years this way requires ten unique annual files. This is a convenience for users whose training archive is incomplete. Numeric weights are plain arrays loaded with `allow_pickle=False`, without prediction arrays. They do not carry hidden raw observations. [Scaling](scales.json) uses training data only. [Inference checks](inference.json) illustrate the error tolerance. The [base fits](data/fits.json) and [last-value fits](route/fits.json) identify software, seeds, training counts, permutations, loss curves and array digests.

## Refit and cross-check

For all eight folds provide the union of 1981–96 and 2010–25, 32 annual files. Use an empty destination for each step. Fix BLAS and OpenMP threads at one per process. The training commands default to CPU. GPU training used PyTorch with HIP 6.3.25211, with one visible device, and the optional `--device cuda` argument on the two neural commands. Exact fitted values can depend on hardware, library builds and floating-point order. The `--hip-bus` option is an optional physical-device check for compatible systems. Do not pass it for CPU.

~~~sh
python -B storm.py
python -B fit.py raw fits tree 1993 1994 1995 1996 2022 2023 2024 2025
python -B fit.py raw fits tcn 1993 1994 1995 1996 2022 2023 2024 2025
python -B scales.py fits local-scales.json
python -B reconstruct.py raw fits checks tree 1993 1994 1995 1996 2022 2023 2024 2025
python -B reconstruct.py raw fits checks tcn 1993 1994 1995 1996 2022 2023 2024 2025
python -B reduce_storm.py raw fits aggregate
python -B verify_storm.py raw fits aggregate
python -B route_fit.py raw fits extra 1993 1994 1995 1996 2022 2023 2024 2025
python -B route_grade.py raw fits aggregate extra checks-L extra-blocks
python -B verify_route.py raw fits aggregate extra checks-L extra-blocks
~~~

`fits` and `extra` contain case probabilities and stay local. The grader requires complete, hashed forecast sets. The separate audit reconstructs training windows by direct hour parsing, reruns the tree and state-only predictors, and reissues the TCN via CPU dilated convolutions. The release contains aggregate scores, manifests, normalization and numeric weights. Its CPU audit compares issued probabilities to 3×10⁻⁵ for the neural network, 10⁻¹² for refitted trees, and exact agreement for empirical rates. A second scorer reconstructs the two event definitions, the later window, alert leads and the hours of eligible onset. To reconstruct tables from your own aggregates run the following commands with a fresh existing `results-local` directory.

~~~sh
python -B state.py aggregate results-local
python -B controls.py extra-blocks results-local
python -B pooled.py extra-blocks results-local
~~~

## Timeline and features

Let u be the new issue hour. The target time t is u+24. For each year t starts on January 4 at 00 UTC and steps by three hours through December 31 at 21 UTC. An hourly bin is visible two hours after its start. The 48 visible bins start at u−49 through u−2. Each fold starts its raw history twelve calendar years earlier. Training targets begin after the first history year and a 72-hour warmup. The last training label must be available strictly before December 5 of the preceding year. The later event window removes one additional training target from the registered grid per year. No test outcome is passed into the fitting objective.

The input channels are Dst, solar wind speed, proton density, GSM Bz and field magnitude. Missing values are replaced by zero after training-only scaling and accompanied by observation and availability indicators. The first 24 hours of Dst and all 48 hours of wind remain in all five views. S adds the last Dst, an active bit, age of the last active hour and age of the last transition from above to at or below −50 nT, with 48 for unobserved history. The transition is a one-step crossing, not the verification definition of entry. L places the same final Dst and its access flags at the last temporal position. H provides the entire recent Dst series and the four summaries. B supplies the series without the summaries. S and L expose the same values through different paths.

All TCN fits have 19,769 parameters. Six residual causal temporal blocks of width 32 use dilations 1 to 32 by powers of two. A linear head combines the final representation and four state slots. Each run uses AdamW for 12 epochs and 384 steps. Losses combine standardized Dst and Kp mean squared errors with binary cross entropy on three events. Average probabilities from seeds 11, 37 and 71 before computing Brier loss. The tree sensitivity fits a separate histogram classifier per outcome. P is a smoothed empirical rate by last reading and recency. The protocols are in [CONTROLS.md](CONTROLS.md) and [ROUTE.md](ROUTE.md).

## Uncertainty and event counts

For each calendar year retain final partial blocks. Resample 28 or 56 consecutive days as blocks with replacement within year, jointly across all paired methods and leads. Use 10,000 draws for each span. Center at the observed contrast, divide by each contrast's bootstrap standard deviation and use the 95th percentile of the maximum absolute deviation across the family. A paired interval adds and subtracts that critical value times the standard deviation. All years remain represented. These are conditional resampling bands. They do not measure the chance that the result will recur in a new cycle.

- [State families](results/state_families.csv) cover 24 marginal and 48 conditional comparisons per learner and ten event differences per learner and scale. [Route families](results/route_families.csv) use 18 marginal and 36 conditional route contrasts and 12 opportunity contrasts per learner. [Pooled sensitivity](results/pooled_family.csv) puts 112 marginal contrasts in one family, including the direct comparison of two gains. These extra tests were motivated by prior results.
- [Kp families](results/fusion_families.csv) cover 12 clock by period by lead cells per comparison. The first block starts on the first scheduled day of each period. Every candidate is evaluated on its entire calendar. `paired` uses only report-covered cases.
- [Rolling onset counts](data/rolling.csv) include all verified origins and a histogram of earliest warning leads among distinct hits. At each threshold a false alert is an origin with no onset in its own 6–30 h window. An onset can be credited only once. [Daily counts](data/daily.csv) store the two ends of the score tie at each false positive rate. Linear interpolation yields expected hits. This descriptive ROC comparison is not a deployment rule.

Always cite the exact source and protocol. Raw solar wind and Dst archives may have been revised. The analysis uses archived final Dst in the early period and provisional Dst in the later one, under a simulated access rule. There is no claim of actual real-time access.
