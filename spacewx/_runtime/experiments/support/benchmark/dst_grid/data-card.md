# Frozen D2 input reconstruction

Start with the [end-to-end replay](README.md#rebuild-and-test). The following standalone step reconstructs the +24 h Dst target grid from the archived ledger and matching observations. Run this step from the directory containing the script. It requires Python and NumPy. It runs offline and does not import the project package.

```sh
python -B rebuild_d2_inputs.py --manifest public_manifest.zip --omni OMNI_DIRECTORY --reference legacy.npz --out OUTPUT_DIRECTORY
```

Use the fixed R2 public manifest and a reference NPZ rebuilt by the registered D2 replay. Supply the four local `omni2_{year}.dat` versions for 2022–2025. The tool checks the official file hashes recorded in the manifest, verifies the reference arrays, and requires the extracted Dst and episode IDs to agree with the public ledger. The supplied archive files remain with their original providers. [SpaceWx-Bench historical release](https://github.com/ZubinZhou/SpaceWx-Bench/tree/v1.1.0) · [NASA OMNI2 directory](https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/) · [OMNI2 source credits](https://omniweb.gsfc.nasa.gov/html/citing.html)

## Clocks and source columns

Each row of OMNI2 uses UTC year, day of year and starting hour in its first three fields. The selected values use the positions below. Positions are zero-based and the table matches the R2 parser, which treats values `numpy.isclose` to the specified codes as missing with an absolute tolerance of `0.001` and NumPy's default relative tolerance.

| Scalar | OMNI2 column | Missing code | Unit |
| --- | ---: | ---: | --- |
| Dst | 40 | 99999 | nT |
| Proton bulk speed | 24 | 9999.0 | km/s |
| Proton density | 23 | 999.9 | cm⁻³ |
| IMF Bz, GSM | 16 | 999.9 | nT |
| Average IMF magnetic-field magnitude | 8 | 999.9 | nT |

R2 considers each hourly input usable at the start of the interval plus 1 hour to close and 1 hour of replay margin. For issue `t`, the newest eligible interval starts at `t−2h`. The 24 lag steps use `t−2h` through `t−25h` for each of the five scalars. There is no interpolation or last-valid-value carry. The target is the interval beginning at `t+24h` and ending at `t+25h`. The input time convention is a historical archive proxy. It establishes no original delivery time for the present OMNI2 version.

The episode ID is the first hour of a group of verifying Dst values at or below −50 nT. A gap of more than 24 hours between qualifying observations starts a new episode. Only hours at or below the threshold receive an ID. `truth_nt` and `episode_id` describe verification. The separate feature stream contains only inputs.

## Outputs

| File | Rows | Use |
| --- | ---: | --- |
| `hourly.csv` | 26,280 | Hourly issues from 2023-01-01 00:00 UTC inclusive to 2025-12-31 00:00 UTC exclusive. |
| `grid.csv` | 8,760 | Three-hour issue subset of `hourly.csv`. |
| `issues.csv` | 8,760 | Issue, target and UTC issue-year fold for the full three-hour grid. |
| `features.csv` | 26,280 | Five scalar inputs and five missing flags. `source_hour_utc` is the `t−2h` interval start. |
| `features_warmup.csv` | 23 | Pre-grid feature rows for reconstructing all 24 steps at the first grid issue. |
| `excluded_target_cutoff.csv` | 8 | Original 2025-12-31 three-hour issues whose verifying hours close in 2026. |
| `receipt.json` | | Source and output hashes, and coverage by issue year. |

The two scoring tables use `issue_utc,target_utc,truth_nt,episode_id,legacy_member,latest_dst,missing_cells`. The three-hour no-truth issue list uses `issue_utc,target_utc,fold`. All timestamps use UTC with whole seconds. Empty cells represent unavailable values or the absence of an episode. `legacy_member=1` identifies the 8,055 issues in the original public roster. `missing_cells` counts missing values among the 120 input cells. In the feature stream, read the current row and its preceding 23 rows to reconstruct the input mask and lag values in newest-first order for each scalar.

| UTC issue year | Three-hour issues | Original public | Incomplete scalar histories |
| --- | ---: | ---: | ---: |
| 2023 | 2,920 | 2,690 | 230 |
| 2024 | 2,928 | 2,645 | 283 |
| 2025 | 2,912 | 2,720 | 192 |
| Total | 8,760 | 8,055 | 705 |

All 26,280 target truths and all `t−2h` Dst inputs are present. The 705 newly enumerated three-hour issues have at least one missing scalar lag. The frozen manifest lists `incomplete_scalar_lags` as the sole exclusion for each. The additional eight December 31 issues are outside the new grid and carry `outside_2010_2025_panel_target_cutoff` in the original manifest, since their 24-hour targets fall in 2026.

## Provenance, use and limitations

The end-to-end run uses the complete 2010–2025 OMNI2 archive for the registered training folds. Training windows must be complete, and verifying targets must be available by the training cutoff under the two-hour convention. The 2023, 2024 and 2025 folds respectively have 73,606, 81,653 and 89,553 training issues. Fit cutoffs are December 5 at 00 UTC of the preceding year, with the last training issues on December 1. See `baselines/receipt.json` for exact cutoffs and training hashes. The four files above suffice for the separate verification step once a registered reference is available.

Use for retrospective research on forecast coverage and missing inputs. The observations are revised archive products. Coverage of one storm can change markedly with cadence. Public verification data and lagged copies of historical Dst make a blind test impossible. Do not train on future rows or interpret this as evidence of live alert performance.

We acknowledge the OMNI data providers and the NASA Space Physics Data Facility for [OMNI2](https://doi.org/10.48322/1shr-ht18). We thank the geomagnetic observatories contributing to the [Dst index](https://doi.org/10.17593/14515-74000) and the World Data Center for Geomagnetism, Kyoto. Cite the original providers and follow the [NASA acknowledgements](https://omniweb.gsfc.nasa.gov/html/citing.html) and [WDC Kyoto use conditions](https://wdc.kugi.kyoto-u.ac.jp/wdc/Sec3.html), including the restrictions on commercial use. The project code license does not relicense third-party observations. Obtain the source files from their providers. The calendar supplement distributes schedules, method outputs, summaries, hashes and reconstruction code.
