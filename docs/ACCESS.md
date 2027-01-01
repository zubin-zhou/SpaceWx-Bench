# Rebuild D1–D3 from provider observations

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

[Hugging Face](https://huggingface.co/datasets/Zubin-Zhou/SpaceWx-Bench) · [Zenodo v1.4.1](https://zenodo.org/records/25744709) · [DOI 10.5281/zenodo.25744709](https://doi.org/10.5281/zenodo.25744709)

The 1.4.1 wheel loads six forecast tasks and all three replay query sets offline. It includes SUVI images for D5 and D6 and 92 SWPC files for R1. D2 and optional R1 input reconstruction fetch OMNI2 from NASA SPDF on first use and verify the files before caching. Kyoto Dst observations are not redistributed. Keep the cache private. Auxiliary studies use separate provider downloads. The GitHub kits below use their original acquisition workflows.

**Frozen evaluation.** [Reproduction guide](FROZEN.md) · D7 and R1 use one pre-test risk fit per lead in both windows. The annual-update comparator is a sensitivity analysis.

## Quickstart download

From the [current Quickstart](../examples/quickstart/README.md), run `python start.py --check-inputs` for inputs only or `python start.py --all` for the arrays. Review [terms](../SOURCES.md) first. The [Inputs ZIP](INPUTS.md) supplies six Solar Orbiter files. Quickstart retrieves 92 SWPC files from NASA CCMC/ISWA and 17 OMNI2 files from NASA SPDF (16 for D2 plus the January–September 2026 prefix for R1). The stored proxy still verifies all 108 files. For a separate checkout or Starter, copy the D3 directory from the Inputs ZIP into a new cache before running the commands below.

## Prepare the supplied files offline

Use Python 3.11 in a full checkout or an extracted Starter. Keep the cache outside that folder. The ML ZIP also includes this same Starter.

~~~sh
python wxbench.py offline --cache ../observations --audit ../inputs.json
~~~

This command makes no provider requests. It validates and installs the existing 227 Wind and Parker Solar Probe files plus two preserved JPL vector tables. You can repeat it with the same cache and a fresh audit filename. An existing conflicting edition is never replaced. The JSON lists missing data by name, SHA-256 and task. Fifteen annual OMNI2 files are shared by D2 and the proxy and counted once.

| Workflow | Additional provider files with Starter alone |
|---|---:|
| Read saved scores, run the three examples or use D4–D7 | 0 |
| Rebuild D1 and prepare its 219 Wind files | 0 |
| Rebuild D2 and D3 | 16 OMNI2 + 6 Solar Orbiter |
| Add the optional R1 historical proxy to all seven tasks | 93 more, 115 total |

To fetch only remaining inputs after reviewing the source terms, run the following in order. A changed file stays unverified. Keep the verified cache for future runs.

~~~sh
python wxbench.py data --cache ../observations --fetch --audit ../scalar.json
python wxbench.py proxy --source ../observations/proxy --reuse-d2 ../observations --fetch --audit ../history.json
~~~

For a machine without internet access, install the listed Python dependencies beforehand. Data distribution and Python installation are separate. The optional **images** command accepts a separate verified research archive. Neither public ZIP contains SUVI or LASCO data. No image download is attempted.

For the separate D7 to R1 historical proxy, use the [108-file check and optional retrieval](START-HERE.md#4-rebuild-from-provider-files). D4–D7 forecast examples and the OMNI warning trial work offline.

[Start](START-HERE.md) · [Credits and usage conditions](../SOURCES.md) · [Data card](DATA_CARD.md) · [Access inventory](access.json)

Use a separate Python 3.11 environment. Run from the root of the extracted starter or checkout. Keep raw observations, receipts and predictions outside the project. Review the source terms before requesting any data.

## Start with one task

~~~sh
python -m pip install -r docs/requirements/scalar.txt
python wxbench.py data --tasks D2 --audit ../required.json
python wxbench.py run --tasks D2 --cache ../observations --fetch --out ../dst
~~~

The second command lists the 16 required files, URLs and expected SHA-256 digests offline. The third downloads missing inputs, verifies editions, builds calendars and scores the reference model. Expect **22.430920 nT RMSE** in **../dst/run/primary.csv**. Check **../dst/inputs.json** for file identities and recovery status. Reuse the prepared calendar with **python wxbench.py run --tasks D2 --calendars ../dst/calendars --model example.py --out ../new-model**.

## Recover all inputs and work offline

| Cache folder | Source | Items | Expected reference loss |
|---|---|---:|---|
| D1/wind | Wind MFI and merged files | 219 | 4.369873 nT |
| D2 | OMNI2 annual files, 2010–2025 | 16 | 22.430920 nT |
| D3 | 14 merged files and two [preserved JPL vector tables](../experiments/support/companions/horizons-vectors/README.md), each with a receipt | 16 | 101.140010 km/s |

~~~sh
python wxbench.py data --cache ../observations --fetch --audit ../retrieval.json
python wxbench.py data --cache ../observations --audit ../verified.json
python wxbench.py run --tasks D1 D2 D3 --cache ../observations --out ../scalar
~~~

Only **--fetch** enables observation requests. The first command checks all 251 items and uses the bundled snapshot before requesting at most 22 files on an empty cache, with retries for transient failures. The last two commands use local inputs only. To fit all seven tasks, add **D4 D5 D6 D7** to the task list. To inventory every expected file without accessing your cache use **python wxbench.py data --audit ../inventory.json**.

## Rebuild both paths

For a full local reproduction, start in the extracted starter or checkout with Python 3.11. Check [provider conditions](../SOURCES.md) first. Use fresh output paths and keep the two private caches for subsequent runs.

~~~sh
python -m pip install -r docs/requirements/scalar.txt
python wxbench.py data --cache ../observations --fetch --audit ../scalar-files.json
python wxbench.py run --tasks D1 D2 D3 D4 D5 D6 D7 --cache ../observations --out ../scalar
python wxbench.py proxy --source ../inputs --reuse-d2 ../observations --fetch --audit ../proxy-files.json
python wxbench.py doctor proxy --source ../inputs
python wxbench.py trial --source ../inputs --out ../proxy
~~~

The first cache contains 249 provider files (227 bundled with Starter) and two bundled vector tables. Of 108 proxy inputs, 15 match D2 by name and SHA-256. With a complete D2 cache this leaves 93 provider files, or **342 distinct provider inputs** across both paths. With Starter and Inputs, 325 are packaged and 17 require retrieval. Reuse creates independent copies. A revised cache entry is never replaced. Retry failed fetches with the same cache and a fresh audit path. Omit `--fetch` for offline checks. Inspect `../scalar/run/primary.csv` for all seven scores and `../proxy/verified.json` for the warning trial. The example predictor and the paper's History reference are different models.

**Provenance and use.** Both feeds use Kyoto provisional Dst from the registered OMNI2 files during replay. The proxy adds 46 monthly ISWA responses each for SWPC plasma and magnetic field. Dst is retrospective. Check [WDC Kyoto’s rules](https://wdc.kugi.kyoto-u.ac.jp/wdc/Sec3.html) and keep provider inputs local.

## If verification stops

**Keep the audit file.** For an exact refit, recover the registered bytes from your own verified cache or an authorized provider archive. Run the same offline check on that copy. A matching filename or date alone is insufficient. Do not share restricted observations. When permitted, retain the original bytes, acquisition date, provider URL and hash with your private experiment records.

| Unavailable input | What still works offline | What needs the exact edition |
|---|---|---|
| Historical solar wind or spacecraft file | **python wxbench.py paper --resample** reproduces D1–D3 comparisons from block or orbit losses. | Refitting or scoring a new forecast on the affected raw calendar |
| One of the 108 proxy files | **python wxbench.py coverage --solve** reproduces the two-run comparison from event and file records. | Refitting the historical proxy and preparing alternative predictions on that feed |
| No provider access | **python wxbench.py link --out ../trace** fits a model on the bundled retrospective OMNI inputs. | Direct comparison to the proxy services requires the proxy inputs. |

If the exact version cannot be recovered, document the mismatch. Use a separate calendar and identifier for revised data. Report [the original benchmark](RELEASE.md) and the revised experiment separately.


- **Interrupted or missing file**. Retry with the same cache and a new audit filename or output directory. Completed files that pass verification are skipped. A missing D3 receipt can be reconstructed from matching bytes.
- **Different edition or conflicting receipt**. Check the per-file report. Existing files stay untouched. Use a clean cache or recover the exact edition from an authorized archive. Preserve any original and its receipt together. A digest identifies an edition but cannot ensure future access. [Provider checks](../experiments/value/availability.md) describe an earlier retrieval.
- **Wind prefix only**. Local verification requires the registered bytes. When downloading an extended 2026 merged file the fetcher retains the pinned prefix only after its hash matches. It records the full response hash and the retained hash. For a local extended copy, request the pinned version in a fresh cache.
- **JPL table**. The digest covers the vector section between the Horizons markers. Each receipt also binds the local response bytes. The default route uses the two credited tables supplied in the kit. A separate live-provider check is available with **python analysis/tools/benchmark.py fetch --tasks D3 --provider-only --out ../live**.
- **Unavailable edition**. Report the blocked task. D4–D7 and R1–R3 remain available independently.

## Further checkout workflows

[Data card and maintenance](DATA_CARD.md) · [Machine-readable task records](dataset.jsonld) · [Paired checks](../experiments/validation/README.md)

[Quickstart, verified downloads and fallback paths](../experiments/value/README.md) · [Compared resources](../experiments/value/COMPARISON.md)

Run `python analysis/tools/benchmark.py inputs --json` without network access. The optional `python analysis/tools/benchmark.py fetch --tasks D2 --out private` retrieves pinned historical files into a fresh private directory, writes audit.csv and returns a nonzero status on incomplete access.

For these additional commands, use a full checkout. For the environment see [setup](START.md). Use a fresh output path for each run.

```sh
python analysis/tools/benchmark.py catalog
python analysis/tools/benchmark.py core --out example
python analysis/tools/benchmark.py inputs --json
```

Catalog lists the development splits. Core replays stored predictions. Inputs inventories external editions without downloading them. D1 to D3 official scores require the pinned versions. D4 to D7 can use offline records. A forecast count includes repeated decisions or verification variants. Target counts here are sums within task folds, not independent observations. R1, R2 and R3 reuse D7, D6 and D5 records.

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
python analysis/tools/benchmark.py inputs --tasks D1 --d1 PATH --local-only --prepare new-local
python analysis/tools/benchmark.py inputs --tasks D2 --prepare new-provider
```

The second example may contact providers. For D3 use --tasks D3 and optionally --d3 PATH with --local-only. On a checksum or receipt failure, recover the matching edition or stop. Never silently substitute a later release. Report edition problems with task, version and digest, omitting local paths. Pin the checkout commit and archive access.json with scores. Changed editions require a new manifest and separate scores.

## Rebuild the two full comparison studies

```sh
python analysis/tools/benchmark.py study --out scores
python analysis/tools/benchmark.py time --out resampled
```

Use Linux with g++ (C++17, or set CXX to an equivalent compiler) or an x64 MSVC shell. Linux loads ELF libraries with the existing .dll filenames. Both runners compare every generated reference table to its stored bytes. This checks scoring of archived forecasts, not model retraining. See the [paper guide](../paper/README.md) for figure inputs.
