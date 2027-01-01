# Does the score change because of the rows or the values?

[Run the table checks](check.py) with standard Python. [Forecast coverage](dst.csv) · [Three-field substitution](substitute.csv) · [Paired intervals](uncertainty.csv) · [Edition replay](latency.csv)

**What the comparison measures.** [SuryaBench](https://github.com/NASA-IMPACT/SuryaBench/blob/ce8b841bb999a7a917bcc004cd17a57ca2109b81/solarwind/README.md) curates background solar wind. For our 24-hour Dst forecast we ask how much the apparent model advantage changes if we require all 24 hours of that series. This requirement belongs to our downstream test. The external task predicts wind speed. We make no claim about its leaderboard or the causes of individual gaps.

1. Keep every D2 issue in 2023 and 2024 whose history ends within the published test span. On 5,841 calls the ridge RMSE minus LightGBM RMSE is 0.610 nT. Requiring the external history at UTC lags 25 through 2 retains 4,353 calls and 28 of 65 targets with Dst at or below −100 nT. With the same forecasts the gap becomes 0.007 nT. Most of the change occurs in 2024. [Annual and pooled results](dst.csv)
2. On those 4,353 calls, substitute released speed, density and GSM Bz while retaining Dst, total field and fitted models. Either RMSE changes by less than 0.0001 nT. [Common values](fields.csv) · [Exploratory equal-count sampling within month and issue hour](thinning.csv). The latter breaks dependence and serves only as a descriptive control.
3. Repeat the sample check on the external wind speed target, using a separate historical speed model. [Annual results](speed.csv) · [Row offsets](clock.csv). The release calendar is retrospective. Missingness may depend on later information.
4. Give the [WeatherBench-X latency selector](https://weatherbench-x.readthedocs.io/en/latest/how_to/forecast_latency.html) target-specific editions and a printed-time gate. Repeating selection after each removal reproduces 21,557 links, including 12,539 alternatives. [Shared bulletin deletions by model pair](pairs.csv). The column both counts deletions affecting both R1 alert outcomes and R2 daily alerts. both_backup changes the R1 contrast to ordered backups versus direct fallback after removal. Each scenario removes a single file.

For Figure 2 including the native-complete sample, see the [storm comparison](../../forecast-audit/README.md).

## Fast path for the paper figures

| Goal | What to run | Requirements |
|---|---|---|
| See the two coverage controls | Open [Evidence.html](../../../docs/reports/Evidence.html) locally | Browser only |
| Recompute gaps and archive differences | Run python evidence.py from the project root | Standard Python, released aggregates |
| Score your own model | Follow [START-HERE](../../../docs/START-HERE.md) | Python 3.11 and NumPy 2.2.6 for the offline tasks |
| Check the original speed target | Run the speed-only commands below | Two published tables, Python and NumPy |
| Refit the external coverage and measurement controls | Use the command below in a full checkout | 16 verified annual files or a prepared D2 calendar, external wind release and CPU LightGBM |

### Full D2 run from the checkout root

Use a fresh private output directory outside the checkout and an environment with Python 3.11, numpy==2.2.6, scipy==1.15.3 and lightgbm==4.6.0. Read the [access conditions](../../../docs/ACCESS.md). Inspect input hashes before fetching. The original files stay local. Provider editions can change.

~~~sh
python analysis/tools/benchmark.py inputs --tasks D2 --json
python experiments/comparisons/external/reproduce_dst.py --originals RAW_D2 --download-wind --out ../dst-run
~~~

RAW_D2 is the directory of annual files. To request the matching provider editions, use python analysis/tools/benchmark.py fetch --tasks D2 --out ../raw-run and check its audit before proceeding. Alternatively replace --originals RAW_D2 with --prepared PATH_TO_LOCAL_D2 to use a trusted, prepared calendar containing dst-grid and folds. Replace --download-wind with --wind WIND_DIR for fully offline execution using the pinned train.csv, test.csv and README.md. Hash mismatches stop the run.

The runner uses the same verified input loader and evaluation code as the separate commands. It compares seven output tables against the published aggregates, including counts, paired intervals, the substitution check and the wind-speed example. Inspect dst.csv, uncertainty.csv and substitute.csv in external-results. Printed wall time depends on the host and download route. If a check fails, keep the failed directory for inspection and choose a new output directory on retry.

## Reproduce

Use a clean working directory outside the checkout. Set CODE to the absolute path of this external folder. Use Python 3.11 with NumPy 2.2.6. Outputs go to external-results in the working directory. Fetch checks [pinned source hashes](sources.json) and requires network access unless the files are cached. The wind tables are from [NASA-IMPACT](https://huggingface.co/datasets/nasa-impact/Surya-bench-solarwind/tree/20547a25cbd3aaa359e9cda18be913b94c225e7b), CC BY 4.0 per the data card. WeatherBench-X uses Apache 2.0. Review downloaded code before importing it.

~~~sh
python "$CODE/check.py"
python "$CODE/fetch.py" --speed-only
python "$CODE/solar.py" --speed-only
~~~

The last command fits ridge with penalty 0.001 on train only. It uses a 24-hour history, two hours of delay, a 24-hour forecast horizon, training means and missingness indicators. Persistence uses the most recent valid hour or the training mean. Each split starts after 49 hours to avoid crossing boundaries. Intervals use 2,000 paired draws of 28-day blocks within issue years for Dst and target years for wind speed.

For bulletin replay add xarray 2025.1.2, pandas 2.2.3, absl-py and scipy 1.15.3. The selector alone is called, with zero fixed delay. Our adapter handles target coverage and printed time.

~~~sh
python "$CODE/fetch.py"
python "$CODE/replay.py"
~~~

For Dst, work in a [prepared model workspace](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/coverage/atlas/models/README.md) with the verified D2 grid and folds under local/D2 and LightGBM 4.6.0. Use the current checkout for the following scripts. Fetch in this workspace too. The refit checks all four aggregate RMSEs against the original [matrix](../matrix.csv) before filtering. Set OPENBLAS_NUM_THREADS=1. Substitution refits the full tree deterministically and checks the original outputs before changing any values.

~~~sh
python "$CODE/fetch.py" --speed-only
python "$CODE/../code/factorial.py" D2
python "$CODE/solar.py"
python "$CODE/control.py"
~~~

The timing and model checks use previously studied periods. Substitution and matched thinning were added after inspecting the initial selection results.
