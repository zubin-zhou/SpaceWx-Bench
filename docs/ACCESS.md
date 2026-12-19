# D1–D3 | Edition checks and recovery

[Start](../README.md) · [Credits and usage conditions](../SOURCES.md) · [Data card](DATA_CARD.md) · [Access inventory](access.json)

The D1–D3 audit checks **251 items**. The default recovery route needs **249 provider files** and uses the two [preserved JPL tables](../experiments/support/companions/horizons-vectors/README.md) in this kit. These two are table extracts with their source credit. See the [availability audit](../experiments/value/availability.md) for a dated provider check. Obtain the required files under their applicable terms. Keep input folders and outputs outside version control. D4–D7 and R1–R3 work without these files.

The full recovery test used a verified local cache for all 249 provider files and the two preserved vector tables. All 251 items matched. The default example, the history-table checks and the scalar calendar build are separate workflows. A successful local recovery does not establish current availability at provider sites.

## Inspect without contacting providers

Run the first command from the starter or checkout root to list expected hashes. The second compares a complete local folder, returns a nonzero status on mismatch and still writes the report. It expects all 251 items in place, including receipts for D3. If you have only the 249 external files, skip to [recover a cache](#recover-a-cache).

~~~sh
python analysis/primary/bench.py inputs --audit required.json
python analysis/primary/bench.py inputs --sources raw --audit actual.json
~~~

| Path | Items | What is checked |
|---|---:|---|
| raw/D1/wind | 219 | Wind MFI and merged files, full digests |
| raw/D2 | 16 | OMNI2 annual files from 2010 through 2025, full digests |
| raw/D3 | 16 | 14 merged files plus 2 JPL vector tables, each with its receipt |

The JSON records source, file, expected hash, observed hashes where available and status. D3 checks the receipt against the actual bytes and the registered table hash for JPL. Direct inspection flags a matching Wind prefix alone as incomplete. The fetch route can extract the registered prefix of the extended 2026 merged Wind file after matching its digest. It records the original hash and the exact bytes retained. Preserve the original file and receipt together. Do not turn a different edition into an accepted input by editing a manifest.

Review the [provider and credit table](RELEASE.md#access-and-credit-by-task) before acquiring any data. The code license applies to software. Keep local observations, credentials and row predictions out of public repositories.

## Rebuild and score

The scalar route uses a separate environment. The following versions reproduce the reference run with Python 3.11.14. The last two commands reuse local files and need no provider access.

~~~sh
python -m pip install numpy==2.2.6 scipy==1.15.3 pandas==2.3.3 scikit-learn==1.7.2 xarray==2024.11.0
python analysis/primary/bench.py prepare --sources raw --out calendars --audit checked.json
python analysis/primary/bench.py example --tasks D1 D2 D3 --calendars calendars --out scalar
~~~

See **scalar/primary.csv**. With the pinned inputs the ridge losses are about 4.369873 nT, 22.430920 nT and 101.140010 km/s. Use **--tasks D2** to work on just one task.

## Recover a cache

Use the scalar environment above. The command checks each cached file, fills the two trajectories from bundled tables and builds a fresh calendar. The **--fetch** switch allows it to contact providers for missing external files. Only use this route when permitted.

~~~sh
python analysis/primary/bench.py prepare --sources raw --fetch --out recovered --audit recovery.json
python analysis/primary/bench.py example --tasks D1 D2 D3 --calendars recovered --out recovered-scores
~~~

Inspect **recovered-source/audit.csv** to see which bytes came from a local copy, a preserved vector or a provider. **recovery.json** lists the expected and observed identities. For strictly offline builds use the complete verified source directory and omit **--fetch**.

## Retrieve available editions only when permitted

After reviewing the provider terms, explicitly enable network access if needed. Use a fresh output and audit path.

~~~sh
python analysis/primary/bench.py prepare --fetch --out fresh --audit retrieval.json
python analysis/primary/bench.py prepare --sources fresh-source --fetch --out retry --audit retry.json
~~~

The first command keeps its cache and audit.csv under **fresh-source**. It uses the bundled JPL vectors by default. On interruption, preserve this folder. The second command checks local copies and requests missing files. For a changed file, set the mismatched copy aside in a separate archive first. A retry against the same cached bytes will continue to flag the error. Check the retrieval log, missing files, receipt mismatches and changed editions. A provider can revise or remove a file. A digest identifies an edition and does not guarantee its continued availability. Recover the original edition from an authorized archive or report the affected task as unavailable. Do not publish private caches. Offline tasks remain usable independently. For a provider-only check including live requests to JPL, use **python benchmark.py fetch --tasks D1 D2 D3 --provider-only --out private**. This command contacts providers and requires no existing cache.


## Further checkout workflows

[Data card and maintenance](DATA_CARD.md) · [Machine-readable task records](dataset.jsonld) · [Paired checks](../experiments/validation/README.md)

[Quickstart, verified downloads and fallback paths](../experiments/value/README.md) · [Compared resources](../experiments/value/COMPARISON.md)

Run `python benchmark.py inputs --json` without network access. The optional `python benchmark.py fetch --tasks D2 --out private` retrieves pinned historical files into a fresh private directory, writes audit.csv and returns a nonzero status on incomplete access.

For these additional commands, use a full checkout. For the environment see [setup](../START.md). Use a fresh output path for each run.

```sh
python benchmark.py catalog
python benchmark.py core --out example
python benchmark.py inputs --json
```

Catalog lists the development splits. Core replays stored predictions. Inputs inventories external editions without downloading them. D1 to D3 official scores require the pinned versions. D4 to D7 can use offline records. A forecast count includes repeated decisions or verification variants. Target counts here are sums within task folds, not independent observations. R1, R2 and R3 reuse D7, D5 and D6 records.

| Task | Sources | Access | Calls | Targets within folds | Conditions to check |
|---|---|---|---:|---:|---|
| D1 | Wind MFI and merged plasma | 219 files | 692 | 692 | Provider credit and edition pins |
| D2 | OMNI2 and Kyoto Dst | 16 annual files | 8760 | 8760 | NASA and upstream credits, Kyoto scientific use conditions |
| D3 | COHOWeb and JPL Horizons | 14 files and 2 trajectories with receipts | 1340 | 1340 | Mission and provider credits, vector table hashes |
| D4 | SWPC, GFZ and DGD | Offline after setup | 38720 | 4840 | Provider terms, GFZ CC BY 4.0 |
| D5 | SWPC and flare catalogs | Offline after setup | 4840 | 605 | SWPC and catalog-specific terms |
| D6 | SWPC radio reports | Offline after setup | 3012 | 1004 | SWPC source terms |
| D7 | Native probabilities, SWPC and GFZ | Offline after setup | 9664 | 4840 | Derived predictions and GFZ CC BY 4.0 |

[Machine-readable split and access data](access.json) · [Source notices](../SOURCES.md) · [Forecast updates](UPDATE-SOURCES.md) · [Scoring terms](../experiments/support/scoring/RIGHTS.md). These notices govern source use. The code license does not cover third-party data. Keep originals and individual predictions local.

## Reproduce the Dst coverage analysis

Start with the [coverage and substitution guide](../experiments/comparisons/external/README.md). Run python evidence.py from the checkout for the arithmetic check. Rebuilding the models also requires 16 annual OMNI2 files containing Dst, a verified SuryaBench release, and LightGBM. No GPU is needed. The commands below build calendars, not the model fits. Keep the working directory outside Git.

## Prepare a scalar task

```sh
python benchmark.py inputs --tasks D1 --d1 PATH --local-only --prepare new-local
python benchmark.py inputs --tasks D2 --prepare new-provider
```

The second example may contact providers. For D3 use --tasks D3 and optionally --d3 PATH with --local-only. On a checksum or receipt failure, recover the matching edition or stop. Never silently substitute a later release. Report edition problems with task, version and digest, omitting local paths. Pin the checkout commit and archive access.json with scores. Changed editions require a new manifest and separate scores.

## Rebuild the two full comparison studies

```sh
python benchmark.py study --out scores
python benchmark.py time --out resampled
```

Use Linux with g++ (C++17, or set CXX to an equivalent compiler) or an x64 MSVC shell. Linux loads ELF libraries with the existing .dll filenames. Both runners compare every generated reference table to its stored bytes. This checks scoring of archived forecasts, not model retraining. See the [paper guide](../paper/README.md) for figure inputs.
