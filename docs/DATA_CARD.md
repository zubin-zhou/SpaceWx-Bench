# SpaceWx-Bench data card

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

[Hugging Face](https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench) · [Zenodo v1.4.1](https://zenodo.org/records/25744709) · [DOI 10.5281/zenodo.25744709](https://doi.org/10.5281/zenodo.25744709)

The 1.4.1 wheel loads six forecast tasks and all three replay query sets offline. It includes SUVI images for D5 and D6 and 92 SWPC files for R1. D2 and optional R1 input reconstruction fetch OMNI2 from NASA SPDF on first use and verify the files before caching. Kyoto Dst observations are not redistributed. Keep the cache private. Auxiliary studies use separate provider downloads. The GitHub kits below use their original acquisition workflows.

## Data scope

The seven development tasks and three service replays use the sources listed below. The [Wind and PSP snapshot](SNAPSHOT.md) contains 227 files. The separate [Inputs archive](INPUTS.md) contains six Solar Orbiter annual files and a register of 92 SWPC monthly responses. Obtain these responses and OMNI2 directly from NASA. See [SPDF data citations](../SOURCES.md#spdf-data-citations). The [source terms](../SOURCES.md) apply to each component. The code license does not cover third-party data.

The [Records study](../experiments/records/RIGHTS.md) includes parsed Belgian forecasts under the ROB use conditions. Copies are nested in other kits, including Start, Quickstart and Offline. These forecasts are outside the seven development tasks. The [offline AIA study](AIA.md) distributes pooled features and frame identifiers. The [HMI controls](PHYSICS.md) provide retrieval code and summary results. Neither kit includes the original FITS files.

For D2 and R1, the archive cutoff concerns observation times. The original R1 Proxy comparison uses archived SWPC solar wind and retrospective Kyoto provisional Dst. The warning study refits R1 without Dst. See the [Kyoto definitions](https://wdc.kugi.kyoto-u.ac.jp/wdc/pdf/AEDst_version_def_v4.pdf). The image archive includes processed SUVI inputs and prediction-level C2 evidence. Read the source notices in each kit.

**Frozen evaluation.** [Reproduction guide](FROZEN.md) · D7 and R1 use one pre-test risk fit per lead in both windows. The annual-update comparator is a sensitivity analysis.

**Replay IDs.** R1 pairs D7 storm alerts, R2 replays D6 radio flux and R3 replays D5 flare days. The stable protocol codes are T1, T3 and T2, respectively. Use the [migration table](TASKS.md#commands-and-compatibility) for older results.

[Fit the reference or submit predictions](START-HERE.md) · [Rebuild the observation cache](ACCESS.md) · [Report a model](RELEASE.md#training-and-pretraining-disclosure) · [Version and correction policy](RELEASE.md#version-and-correction-policy)

Use **python wxbench.py data --audit ../inventory.json** for file identities and source locations. The public schedule fixes the evaluation sample. Use **python wxbench.py export** with a new **--out** directory to obtain the screened model inputs, paired test keys and per-fold manifests. Public test outcomes support reproducibility. Keep them out of model selection and disclose external training data.

[Dataset metadata](dataset.jsonld) · [Access by task](access.json) · [Folds and exclusions](../experiments/resource/manifest.csv) · [Edition checks](../experiments/value/availability.md) · [Attribution](../SOURCES.md)

## Intended use

Compare forecasts made at specified times, isolate the information a predictor receives and test shared dependence on archived files. Seven development tasks produce 67,028 scheduled calls across 13 chronological splits. Separate verification clocks, products and repeated updates can refer to one physical outcome. These counts measure workload. Do not use them as the sample size for independent statistical tests.

## Reuse the main example

The [warning guide](../analysis/warnings/README.md) distinguishes three paths. The starter includes daily false hours and event notice changes for 231 validation rules and four delay scenarios. It also includes retrospective OMNI probabilities and bulletin versions for new predictions. The [historical proxy manifest](../analysis/history/data/input_manifest.csv) lists 108 provider files. A complete D2 cache supplies 15 matching files by name and SHA-256, leaving 93 more to obtain under the providers' terms. See the [access guide](ACCESS.md) for reuse instructions. No proxy measurement series or individual proxy probabilities are bundled. The separate 251-file inventory below describes D1 through D3.

## What is included

| Task | Source and target | Access and credit | Evaluation unit |
|---|---|---|---|
| D1 | Wind MFI and plasma, field magnitude at 72 h | 219 pinned files, NASA SPDF and instrument teams | Scheduled issue, RMSE in nT |
| D2 | OMNI2 and Kyoto Dst at 24 h | 16 pinned annual files, [D2 sources](../experiments/updates/refresh/sources.md) | Scheduled issue, RMSE in nT |
| D3 | PSP and Solar Orbiter radial speed at 24 h, both directions | 14 annual files and 2 preserved [JPL vector tables](../experiments/support/companions/horizons-vectors/README.md). Credit both missions and JPL. | Average squared error within each verified orbit, weight orbits equally, then take the square root |
| D4 | SWPC Kp updates, GFZ or DGD verification | Packaged, [update sources](UPDATE-SOURCES.md) | Brier per clock, cycle and label |
| D5 | SWPC outlook, X1+ flare peak in UTC day | Packaged, [update sources](UPDATE-SOURCES.md) | Brier by update and label |
| D6 | SWPC F10.7 reports, observed daily flux | Packaged, [radio sources](../experiments/generalization/radio/sources.md) | MAE in sfu by lead |
| D7 | Native Kp probabilities and SWPC updates, GFZ Kp | Packaged, [input and label credits](../experiments/choice/CREDIT.md) | Brier at 24 and 48 h |

D1–D3 require prepared calendars. The [edition guide](ACCESS.md) covers recovery and local preparation in the starter or checkout using 249 external files and two bundled trajectory tables. D4–D7 can run offline after setup. D7 is stored as KP. The [access inventory](access.json) records data terms and file requirements separately from the MIT software license. Source terms remain in force. For GFZ Kp, see the [source attribution and transformation notes](../SOURCES.md). Keep upstream files, receipts with local paths and individual predictions private. The published material is an evaluation resource with derived records and reconstructible calendars. It does not relicense all provider data.

## Dataset map

[Figure 2](../paper/SpaceWx-Bench-KDD-2027-preview.pdf#page=2) links each forecast to its data and evaluation. **R1–R3 reuse forecast records.** A data source listed here may provide inputs, verification labels, or an independent check. Some kits contain derived records or saved forecasts only.

| Forecast | Input data | Verification and replay |
|---|---|---|
| D1 · Field strength | NASA SPDF Wind magnetic field (MFI) and plasma (SWE) | Wind field magnitude. [Spacecraft files](SNAPSHOT.md) |
| D2 · Dst | NASA OMNI2 solar wind and Kyoto Dst histories | Kyoto Dst at 24 h. [Rebuild inputs](ACCESS.md) |
| D3 · Radial speed | Parker Solar Probe and Solar Orbiter plasma records, JPL Horizons trajectories | Hold out one spacecraft at a time. [Input sources](../SOURCES.md) |
| D4 · Kp | NOAA SWPC successive geomagnetic outlooks | GFZ Kp, with NOAA Daily Geomagnetic Data (DGD) for label checks. [Forecast archives](UPDATE-SOURCES.md) |
| D5 · X1+ flare days | SWPC radio-blackout outlooks, optional GOES SUVI images | GOES flare reports and SWPC edited X-ray events (XRA). R3 uses edited labels and the maximum risk across three eligible updates. [Label sources](UPDATE-SOURCES.md) |
| D6 · Radio flux | SWPC observations and forecasts, optional GOES SUVI images | Canadian F10.7 measurements. R2 uses one daily report across three leads. [Flux series and archive checks](../experiments/generalization/radio/sources.md) |
| D7 · Storm risk | SWPC Kp outlooks and a frozen OMNI2 risk model | GFZ Kp. R1 pairs two leads and counts the first timely warning per storm. [Kp and bulletin sources](../experiments/choice/CREDIT.md) |

**R1 feeds.** The original Proxy uses archived SWPC solar wind from NASA CCMC/ISWA. The alternative uses retrospective OMNI solar wind. Both include Kyoto provisional Dst from OMNI2. The [warning study](FROZEN.md) refits the Proxy services without Dst, including the fallback. The Bulletin versus History comparison matches 127 false alarms on 2,559 quiet validation targets per service. The joint ceiling allows fewer.

| Additional data | Role in the study |
|---|---|
| GOES-16 and GOES-18 SUVI | Formal solar image evaluation on D5 and D6 with a processing deadline and a scalar fallback. [Image kit](FROZEN.md) |
| NASA/IBM core-SDO AIA and HMI, SDO HMI SHARP | Cached image comparisons on D1, D2 and D5. SHARP adds a local line-of-sight magnetic map on D6. |
| SOHO/LASCO C2 | Historical coronagraph diagnostic on D7 and R1. The kit supports rescoring from stored predictions. [Reproduction scope](REPLAY-MAP.md) |
| SuryaBench calendars and Richardson–Cane ICME catalog | D2 sample selection and overlap checks with fixed forecasts. |
| IEM wire archive and NOAA NCEI editions | Compare issue, modification and receipt times and examine missing reports. |
| E1 · NYISO and E2 · NHC | External tests of the shared-outage method on peak electricity load and eastern Pacific cyclone intensity. |

For separate studies such as MagNet, Helios, Australian Ap forecasts, [Belgian SIDC archive comparisons](../experiments/generalization/transfer/README.md) and [electricity archive checks](../experiments/records/README.md), see the [source inventory](../SOURCES.md). These studies do not add tasks to D1–D7. Historical SEP onset and CME shock-arrival experiments have separate event protocols.

## How to interpret a row

Use [schedule.csv](../experiments/resource/schedule.csv) and the composite key task, fold, issue_utc, target_utc and group. A day-level target identifies a UTC day. A lead to a nominal timestamp and notice before the start of an episode measure different intervals. Check [registry.csv](../experiments/resource/registry.csv) for targets, information sets, external dependencies and test CSV hashes. The [manifest](../experiments/resource/manifest.csv) records first issue and last target for train, validation and test. JSON-LD contains the exact last test issue as well. The scheduled date range varies by task and D1 extends through 17 October 2026.

At each issue, the model may use only the eligible inputs for that row. Archived observation tasks use specified simulated lags. The training screens remove uncertain cells on D4, D5 and D7. A missing input, an absent submitted prediction and a missing label have different meanings. Keep the scheduled call, use the specified input fallback and exclude unknown truth only from the relevant score. A local scorer can verify identities and completeness, but it cannot prevent deliberate test-label access by user code.

## What the three replays add

[bridge.csv](../experiments/resource/bridge.csv) links development keys to counts of issued input options, including zeros. The prepare command exports the options and file calendars.

| View | Parent | Exposure and default interpretation |
|---|---|---|
| R1 | D7 | 9,648 paired calls, 64 and 40 adjacent Kp threshold episodes in two partial windows. Each event gets one timely hit at most. The 5% validation allowance applies to the union of negative bins alerted at either lead. |
| R2 | D6 | 981 complete issues and three leads each. Long-history ablations use intact inputs. The exact outage replay enumerates the short-history input options only. |
| R3 | D5 | Three updates per UTC day. The matched fit uses 1,062 training calls. The edited labels cover 598 of 605 test days with 22 positives. The science labels add seven days and share the 598 other days. |

Two services receive the same missing-file list. The default 5% file cap with up to two runs is a stress test. It is separate from the validation alert allowance. Archive clocks do not measure operator receipt. Forecasts are retrospective and must not be used as safety alerts. Outcomes and source overlap across views. Performance over these dates does not imply transfer to other solar cycles. See [sensitivity checks](../experiments/validation/README.md).

## Maintenance and reproducibility

The data consist of historical physical observations, issued numerical forecasts and derived scores. The tasks do not require personal records. Public inputs may still have attribution or reuse conditions. Preserve the [credits](../SOURCES.md) and the original providers' terms when creating derivatives.

Record the exact Git commit, [citation metadata](../CITATION.cff), fold hashes, calendar digest, input editions, model code and thresholds. The JSON-LD distribution links follow the main branch. Resolve a fixed snapshot by substituting the recorded commit for main and comparing the file hashes. The primary [checksum inventory](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/experiments/support/SHA256SUMS) covers the repository files other than itself. An extracted kit has its own SHA256SUMS.

The repository maintainers review corrections through [issues](https://github.com/zubin-zhou/SpaceWx-Bench/issues). Report the commit, task, fold, command, expected result and observed checksum. Do not attach restricted files. A change to the eligible information, calendar, label, metric or fallback requires a new evaluation identity and a separate comparison. Preserve the earlier commit. Update the fold manifest, access records and metadata together, then rerun the audit and validation commands. There is no automatic rolling update, guaranteed response time or independent archival DOI for this release.

## Interpreting comparisons

The [training disclosure guide](RELEASE.md#training-and-pretraining-disclosure) distinguishes checkpoint availability from the last training observation. Disclose unknown pretraining overlap. The [linked example](REPLAY.md) uses the standard measurement probability. The [observation-history study](../analysis/history/README.md) separately tests richer inputs on two measurement products.

The 67,028 scheduled calls in D1–D7 include repeated targets, clock variants and unavailable labels. R1, R2 and R3 reuse D7, D6 and D5. R1 has 104 events across two partial windows, of which ten reach Kp 7. R3 has 22 positive days among 598 verified days. R2 has 981 complete issues. The same bulletin can affect multiple services. Samples and comparisons overlap.

The default file stress allows at most two runs and at most 5% of files. A separate 5% allowance applies to validation negatives in alert calibration. Neither percentage estimates operational risk. Historical receipt times, future performance and the relative value of a warning are unknown. Check the unmodified issue schedule, version manifest and fallback policy before comparing submissions.
