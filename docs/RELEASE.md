# Reusing a SpaceWx-Bench result

See the [three reproduction paths](../experiments/forecast-audit/README.md). To check the coverage and archive examples, open [Evidence.html](reports/Evidence.html) locally or run python evidence.py from the checkout or the extracted starter. For training from provider data see the [Dst reproduction guide](../experiments/comparisons/external/README.md). These checks use different inputs.

[External coverage and latency checks](../experiments/comparisons/external/README.md) · [Audit model and input gains](../experiments/comparisons/README.md) · [Compare warning services](reports/Explore.html) · [Rebuild the paper results](../experiments/findings/README.md) · [Use your own model](../START-HERE.md)

[First run](../START-HERE.md) · [Task definitions](TASKS.md) · [Data card](DATA_CARD.md) · [Access inventory](access.json) · [Credits](../SOURCES.md)

## Reproduce the event comparison

Run **python wxbench.py tradeoff --out ../curve** offline for the proxy sensitivity checks. To replace a predictor directly, use **python wxbench.py matched --omni --out ../comparison** with the packaged retrospective features. Keep manifest.json, thresholds.csv and the event and endpoint files together. The [warning guide](../analysis/warnings/README.md) explains how to fit a proxy model with the 154 source files. The original seven-task data release is unchanged. Identify the runner and the new derived records by the Git commit or starter checksum.

## Use a fixed release

Use the commit linked in the paper for the exact inputs and starter. The main branch can change. Verify the extracted archive with **python wxbench.py check** and run **python wxbench.py coverage** to reconstruct the main comparison. If a provider file changes, keep the hash warning and report the mismatch. Recover the registered version or label a new evaluation separately. Keep derived scores for distinct calendars separate. Source terms are in [SOURCES.md](../SOURCES.md) and access requirements in the [data card](DATA_CARD.md).

## Record the comparison

Record the Git commit or the SHA-256 of the downloaded Start ZIP. Keep the adapter, run.json and the scores or endpoint tables. Use git rev-parse HEAD in a Git checkout. For the starter, check the ZIP digest against experiments/support/SHA256SUMS at the commit linked in the paper. To verify an extracted kit before editing, run the following from the directory containing start.py.

~~~python
from pathlib import Path
from hashlib import sha256

for line in Path("SHA256SUMS").read_text(encoding="utf8").splitlines():
    expected, name = line.split("  ", 1)
    if sha256(Path(name).read_bytes()).hexdigest() != expected:
        raise ValueError(name)
print("All listed files match.")
~~~

In the **start.py** workflow, the companion_for field in run.json identifies the underlying input release. The model and CLI hashes describe the local run. The [linked runner](REPLAY.md) records the selected model or CSV route, software versions and result hashes in run.json. Keep that file, the submitted code or CSV hashes and the training declaration together. Report the task and split, target clock, label source, coverage, metric and comparator. For replay, include notice, calibration and file budgets, fallback and decision grouping. Report both endpoints alongside the intact score. Specify the subtraction order. Keep the original order when reading witness lists.

## Training and pretraining disclosure

Record the latest training and validation examples by timestamp, every external source and its version, the model revision, the preprocessing fit window, compute and the trials used for selection. For pretrained models give a documented data cutoff or mark it unknown. Record any known overlap with the test window. Use **--note** with start.py or save these details alongside run.json for the linked replay. The scorer checks keys, coverage and values. It cannot verify an entrant's training history.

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
| D5 and R2 | Packaged evaluation records | SWPC outlooks, edited and scientific flare catalogs. Specify the label source. |
| D6 and R3 | Packaged evaluation records | SWPC radio reports and observation providers. Preserve measurement and forecast attribution. |

The [edition and recovery guide](ACCESS.md) explains all 251 checks. The [observation-history analysis](../analysis/history/README.md) additionally uses NASA CCMC ISWA archives of SWPC solar wind products, quicklook Dst from Kyoto and historical OMNI2. Its summary check uses the released tables. Rebuilding those measurements requires the corresponding input editions and provider terms.

Follow [source notices](../SOURCES.md), [forecast and verification terms](UPDATE-SOURCES.md) and [task-specific records](access.json) before redistributing. Keep restricted files and local paths private.

## Version and correction policy

- Changes to the target, eligible editions, split, score, backup rule or event definition create a new comparison. Preserve the prior commit and identify affected keys. Rebuild the calendar, version inventory and reference results together. Keep results under different protocols separate.
- For documentation and adapter revisions, verify the reference scores and the linked example when rebuilding the starter. Record changes to evidence files, environment versions and checksums.
- To report a problem in the [issue tracker](https://github.com/zubin-zhou/SpaceWx-Bench/issues), include the commit, operating system, Python and NumPy versions, task, command and a redacted error. If a provider has replaced a file, report expected and actual digests. Keep the original version requirement.

The [published scores](../analysis/primary/results/primary.csv) are fixed historical references. The repository does not operate a hidden evaluation server or automatically rank new submissions. Keep results from different input or training contracts separate. The Git commit identifies the version. There is no independent archival DOI, rolling update schedule or guarantee of continued upstream availability.
