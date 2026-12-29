# Reproduce and cite a result

[Hugging Face](https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench) · [Zenodo v1.4.1](https://zenodo.org/records/25744709) · [DOI 10.5281/zenodo.25744709](https://doi.org/10.5281/zenodo.25744709)

The 1.4.1 wheel loads six forecast tasks and all three replay query sets offline. It includes SUVI images for D5 and D6 and 92 SWPC files for R1. D2 and optional R1 input reconstruction fetch OMNI2 from NASA SPDF on first use and verify the files before caching. Kyoto Dst observations are not redistributed. Keep the cache private. Auxiliary studies use separate provider downloads. The GitHub kits below use their original acquisition workflows.

Cite Zhou, Z., Fu, Y., Li, Y., and Zou, Z. (2026). SpaceWx-Bench: A Multimodal Benchmark for Space Weather Forecasting and Warning under Operational Constraints. Version 1.4.1. Zenodo. Cite the input providers separately.

**Frozen evaluation.** [Reproduction guide](FROZEN.md) · D7 and R1 use one pre-test risk fit per lead in both windows. The annual-update comparator is a sensitivity analysis.

[First run](../START-HERE.md) · [Provider inputs](ACCESS.md) · [Data card](DATA_CARD.md) · [Source terms](../SOURCES.md)

Use the [Physics supplement](PHYSICS.md) for the candidate sets, HMI and data age tests. Its README pins the optional inputs.

## Verify the files before scoring

| Starting point | Check | Record with the result |
|---|---|---|
| Extracted starter | `python wxbench.py doctor` verifies the package manifest. | The SHA-256 digest of the downloaded ZIP and the task or replay. |
| Full Git checkout | `python -IBS replay.py` checks the distribution manifest. | The output of `git rev-parse HEAD` and any local modifications. |
| Inputs from providers | `python wxbench.py doctor proxy --source ../inputs` or `python wxbench.py doctor D2 --cache ../observations` | File editions, any differences from the registry and the clock used for eligibility. |

Use Python 3.11. Add `--json` to a doctor command for the full list of unmet prerequisites. If an input differs, preserve the registered digest. Recover the exact edition from an authorized source, or label the evaluation as using another version.

**Edition 2026.12.26.3.** The current CLI follows the paper numbering. Check the [mapping](TASKS.md#commands-and-compatibility) before comparing with earlier results. Match the starter edition to the version in [CITATION.cff](../CITATION.cff). Use the starter linked in that PDF. For an exact copy, compare the ZIP SHA-256 with the entry for **kits/SpaceWx-Bench-Start.zip** in **experiments/support/SHA256SUMS** in the linked checkout. An extracted starter also has its own SHA256SUMS. Keep the ZIP alongside your receipts.

Run **python wxbench.py paper** to check the proxy event totals and bounds. With NumPy 2.2.6, add **--resample --out ../results** to reproduce the paired tests and storm replay.

## Report a comparison

1. Identify the task, target times, split, feature clock, training cutoff, model choices and validation rule. Include the number of verified calls and any missing outputs.
2. Keep the model or CSV digest and input receipts. Keep raw observations and restricted predictions private. For external submissions, use the [forecast](../START-HERE.md#3-bring-a-predictor) or [warning interface](../analysis/warnings/README.md).
3. Compare predictions on the same calendar and feed. When using a filter, record which cases it removes. For R1, report storms gained and lost, notice on shared hits, and false hours separately.
4. For outages, label the subtraction order, file budget, maximum runs and fallback. Keep the intact score, the two attainable endpoints and the file lists. A worst case over fixed dates and a date-resampling interval answer different questions.

Credit the [software](../CITATION.cff) and the providers of the inputs you used. The benchmark provides historical references and local evaluation. Submitted results are not automatically added to a leaderboard.


## Training and pretraining disclosure

Record the latest training and validation examples by timestamp, every external source and its version, the model revision, the preprocessing fit window, compute and the trials used for selection. For pretrained models give a documented data cutoff or mark it unknown. Record any known overlap with the test window. Use **--note** with analysis/tools/adapter.py or save these details alongside run.json for the linked replay. The scorer checks keys, coverage and values. It cannot verify an entrant's training history.

The released [score matrix](../analysis/primary/results/primary.csv) includes the following frozen models on D1, D2, D3 and D6. In the [registered splits](../analysis/primary/results/registry.csv) those tasks start in 2023. The latest targets are October 2026 for D1, December 2025 for D2, November 2025 for D3 and September 2026 for D6. These are retrospective comparisons.

| Frozen model | Evidence on dates | Pretraining data cutoff and overlap |
|---|---|---|
| Chronos-Bolt Tiny | A separate sensitivity check starts at 29 November 2024, an archived checkpoint date | Cutoff unverified. Overlap cannot be excluded. |
| Chronos-2 | The corresponding check starts at 31 October 2025. D3 retains only seven and zero verified targets in its two directions. | Cutoff unverified. Overlap cannot be excluded. |
| TimesFM 2.5 | The [frozen revision](https://huggingface.co/google/timesfm-2.5-200m-pytorch/tree/1d952420fba87f3c6dee4f240de0f1a0fbc790e3) fixes the model used for evaluation | Cutoff unverified. Overlap cannot be excluded. |

A checkpoint date establishes an availability boundary for a sensitivity check. It does not identify the last item in its training corpus. See the [technical reference](https://github.com/zubin-zhou/SpaceWx-Bench/tree/main/docs/technical) for frozen models and date controls. The linked D7 example fits ridge on the training split and uses no pretrained checkpoint.

## Access and credit by task

The MIT license covers software. Provider-specific terms apply to data and derived records.

| Task | Distribution | Source and credit |
|---|---|---|
| D1 | 219 provider files | Wind MFI and plasma investigators, NASA SPDF. Check edition hashes. |
| D2 | 16 annual provider files | NASA OMNI and contributing instruments, WDC for Geomagnetism, Kyoto. Review Kyoto scientific-use conditions. |
| D3 | 14 provider files and two bundled trajectory tables | PSP and Solar Orbiter teams and providers, JPL Horizons. Keep vector receipts and orbit keys. |
| D4, D7 and R1 | Packaged evaluation records | SWPC outlooks and archive credits, GFZ Kp under CC BY 4.0. Identify derived bins, thresholds and merged events. Retain native model credits for D7 and R1. |
| D5 and R3 | Packaged evaluation records | SWPC outlooks, edited and scientific flare catalogs. Specify the label source. |
| D6 and R2 | Packaged evaluation records | SWPC radio reports and observation providers. Preserve measurement and forecast attribution. |

The [edition and recovery guide](ACCESS.md) explains all 251 checks. The [observation-history analysis](../analysis/history/README.md) additionally uses NASA CCMC ISWA archives of SWPC solar wind products, and Kyoto provisional Dst from OMNI2. Its summary check uses the released tables. Rebuilding those measurements requires the corresponding input editions and provider terms.

Follow [source notices](../SOURCES.md), [forecast and verification terms](UPDATE-SOURCES.md) and [task-specific records](access.json) before redistributing. Keep restricted files and local paths private.

## Version and correction policy

- Changes to the target, eligible editions, split, score, backup rule or event definition create a new comparison. Preserve the prior commit and identify affected keys. Rebuild the calendar, version inventory and reference results together. Keep results under different protocols separate.
- For documentation and adapter revisions, verify the reference scores and the linked example when rebuilding the starter. Record changes to evidence files, environment versions and checksums.
- To report a problem in the [issue tracker](https://github.com/zubin-zhou/SpaceWx-Bench/issues), include the commit, operating system, Python and NumPy versions, task, command and a redacted error. If a provider has replaced a file, report expected and actual digests. Keep the original version requirement.

For each correction, document the affected task, fold and release commit in the issue or pull request. Link the fixing commit and record whether the evaluation changed. Verify the checkout with the command above and rerun the affected example. For unchanged evaluation rules, compare verified counts and scores against the prior reference and explain any differences. For a changed protocol, publish the new reference separately. Keep restricted inputs out of issue reports.

The [published scores](../analysis/primary/results/primary.csv) are fixed historical references. The repository does not operate a hidden evaluation server or automatically rank new submissions. Keep results from different input or training contracts separate. The Git commit identifies the version. There is no independent archival DOI, rolling update schedule or guarantee of continued upstream availability.
