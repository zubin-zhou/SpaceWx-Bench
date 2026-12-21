# Ranking reliability under shared input outages

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

A comparison uses the **same missing files for every service and every reuse of each file**. A strict lead requires a positive minimum difference, including the intact case. These historical stress tests describe the stated file sets, scoring rules and competitors. No scenario frequency or operational benefit is estimated.

## Recompute from the full repository

Use Python 3.11 with NumPy 2.2.6, assertions enabled and a new destination. No network, GPU or model training is required for this first command. The smaller comparison kit covers the original evaluator only.

```sh
python experiments/reliability/replay.py trial-reliability
```

This rebuilds Kp tables from the comparison assets and [archived option probabilities](forecasts.npz), replays endpoints, checks the reverse calculations and summarizes the external pair results already on disk. Budget several minutes. Each reference CSV must match exactly or pass a cellwise numeric check (absolute and relative tolerance 1e-10). Exact hash tests for model outputs can be sensitive to hardware and library versions. Reference calculations used Python 3.11.14, NumPy 2.2.6 and one OpenBLAS thread.

| Question | Where to check | Reading the result |
| --- | --- | --- |
| Which version changes the April alert? | [Trace](../../certify/replay/tables/trace.csv), [backup comparison](../../certify/options/tables/kp/backup_pairs.csv) | The controlled entry pair agrees on intact and terminal inputs. |
| Does sharing files matter? | [Roster counts](tables/model1/rosters.csv), [bounds](../../certify/options/tables) | Filter continuous-any-5 and H. Sum the two periods separately for each pool size. |
| How sensitive are leads? | [Outage shapes](tables/kp1/summary.csv), [signed differences](tables/audit1/states.csv), [positions](tables/summary/position.csv) | At file caps 33 and 27, the six-service hit counts fall from 17 to 6 to 2 as more runs are allowed. |
| Do rankings transfer? | [Fixed 2025 lists](tables/audit1/delta.csv), [scenarios](tables/audit1/cases.csv) | Positive utility difference in worst loss favors shared screening. The default ties at 84 equivalent hours. |
| Do additional inputs help? | [Brier](tables/model1/brier.csv), [paired intervals](tables/model1/intervals.csv), [alerts](tables/model1/alerts.csv) | Seed zero includes fixed services and ensembles. All due calls count. |
| Is cross-lead coupling necessary? | [Counts](tables/summary/cross_counts.csv), [pair endpoints](tables/cross3/pairs.csv) | Filter 5 and two. Compare separate, center, lead and low. Count one comparison per pair and test year. |

H counts timely hits. F counts negative hours covered. U is 48H − F in equivalent hours, with 48 additional hours per strong hit if the bonus is enabled. S counts hits on events peaking at Kp 7 or higher. The final number in a rule name is its validation false-positive cap in percent. **This is independent of the file budget.** First credits only the onset bin. Any allows later positive bins with sufficient advance warning. Quiet24 needs 24 quiet hours for separation. Fallback denotes Base. Archive differences and label-targeted stress masks are evaluator inputs. Their use here cannot identify delivery failures or their causes.

## Optional external refit

Acquire the files from the providers under their terms, using [NYISO files and hashes](external/sources/ny.json) under RAW/ny/{key} and [NHC paths, timestamps and hashes](external/sources/nhc.json) under RAW/{key} relative to the [ATCF archive](https://ftp.nhc.noaa.gov/atcf/archive/). Use a dedicated raw directory containing those files only.

```sh
python experiments/reliability/replay.py trial-refit --external RAW
```

This checks sources, extracts the matched rows, verifies coverage, refits eleven folds, checks prediction hashes and reverses the scan. Fold 2019 for eastern Pacific storms lacks eligible training vintages. The common all-missing prediction is the training mean for that lead. Source releases use nominal times. See [terms and attribution](../../../SOURCES.md). Original provider archives are excluded.

## Optional training of the five additional Kp models

Use a clean working directory. Paths below assume the repository root. Prepare RAW/kp_raw and RAW/late_raw following the [Kp manifests](../../kp). Set OMNI_DIR to the directory with omni2_2022.dat through omni2_2025.dat and omni2_2026_Jan-Sep.dat matching [the annual hashes](../../updates/refresh/years.json). Follow the provider guidance in SOURCES.md. Access to the specific historical vintages is required.

```sh
python experiments/certify/options/export.py options
python experiments/reliability/models/prepare.py RAW
python experiments/reliability/models/train.py build
# Set CUDA_VISIBLE_DEVICES to the UUID of one NVIDIA GPU.
# Set GPU_INDEX to its physical index and CUBLAS_WORKSPACE_CONFIG to :4096:8.
for seed in 17 43 101; do
  python experiments/reliability/models/train.py "$seed" "$GPU_INDEX"
done
python experiments/reliability/models/verify_gpu.py
```

Training additionally requires PyTorch with CUDA and nvidia-smi. The original fits used A10 GPUs. The verifier writes refit.npz with the same keys as forecasts.npz. Use a separate checkout to substitute these predictions for exploratory runs. Expect the reference check to report changes if refits differ. Each array follows the 29,868 query option rows in export order. Keys are seed_model with an optional _cpu suffix. Tab, patch, invert, text and multi denote tabular, temporal patches, variable tokens, tabular plus text and patches plus text. All have the same structured branch. Logits are fitted with weighted binary cross-entropy. The 2024 validation set selects checkpoints and thresholds. Archive rank is excluded from these models.

On the original hardware the best checkpoints reproduced GPU forecasts exactly. The largest CPU single-seed difference exceeded the initial 0.00002 tolerance, reaching about 0.000085. [Ensemble alert checks](tables/model1/precision.csv) after refitting cutoffs at 1% and 5% found no changes. This result does not establish bitwise portability.
