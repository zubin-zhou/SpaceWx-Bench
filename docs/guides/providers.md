# Rebuild from provider files

Run commands from the repository root. Use a fresh output directory for each run.

Skip this step for saved alerts or the OMNI example. To fit on the historical proxy, check the 108 provider files before starting. See the [rebuild guide](../../analysis/history/REBUILD.md) for source versions and the [recovery options](../../docs/ACCESS.md#if-verification-stops) if the archive changed.

~~~sh
python wxbench.py proxy --source ../inputs --audit ../inventory-proxy.json
~~~

This offline check writes a receipt even when files are missing. A nonzero exit means the cache is incomplete or differs from the registered bytes. Check **status** and **expected_sha256**. To request missing copies after reviewing [source terms](../../SOURCES.md), run the first command below. Skip it if you have the files. Install the proxy requirements linked below before running the second command.

~~~sh
python wxbench.py proxy --source ../inputs --fetch --audit ../retrieval-proxy.json
python wxbench.py doctor proxy --source ../inputs
~~~

**Already have D2?** Add `--reuse-d2 ../observations` to the proxy command to copy the 15 matching OMNI2 editions. Only 93 other inputs remain. Reuse works offline too. The helper checks up to three files at a time. Use `--workers 1` on a slow connection. [Rebuild both paths](../../docs/ACCESS.md#rebuild-both-paths) with a single Python environment.

The helper saves a file only after its digest matches. It never replaces a conflicting file. Retry interrupted requests with a new audit filename. For **different edition** or a provider revision, keep the newer copy separate and recover the registered version from an authorized archive. If that is impossible, report the refit as unavailable. You can still check the published event counts offline with `python wxbench.py coverage`.

| Goal | Input and check | If a file is missing |
|---|---|---|
| Refit the R1 proxy | Put the 16 OMNI2 files and 92 compressed monthly responses in one folder. Run `python wxbench.py doctor proxy --source ../inputs`. | Match [these registered editions](../../analysis/history/data/input_manifest.csv) using the [rebuild guide](../../analysis/history/REBUILD.md). The monthly digest uses decompressed bytes. |
| Rebuild D1, D2 or D3 | Use `python wxbench.py doctor D2 --cache ../observations` with a parent folder containing D2. Substitute D1 or D3 as needed. | The [access guide](../../docs/ACCESS.md) covers all 249 provider files and two bundled trajectory tables. Start with D2 for a 16-file example. |

Install [proxy requirements](../../docs/requirements/proxy.txt) or [D1–D3 requirements](../../docs/requirements/scalar.txt) in a separate environment for the selected route. With verified proxy inputs, run the following command from the full checkout or starter root.

~~~sh
python wxbench.py trial --source ../inputs --out ../proxy
~~~

Open **../proxy/verified.json**. Check that **feed** is **proxy**, then look under **coverage_and_false_hours**. The first two rows below reproduce the ridge comparison in Table 5. The third is the submitted example. The offline OMNI example uses a different measurement feed.

| Service key | Storms warned | False hours |
|---|---:|---:|
| Bulletin | 29 | 1,077 |
| History | 30 | 894 |
| User | 32 | 1,359 |

Use **coverage** for saved forecasts and **trial** to fit and replay the proxy services. See the [outage protocol](../../docs/PROTOCOL.md#what-makes-two-lost-files-consecutive) for the scheduled slots, archive gaps and independent count check.

Add **--json** to any doctor command for the full list of problems. Exit code 0 means the checked prerequisites match. Code 1 indicates a problem. The command does not download data, run models or change input files. It checks the ZIP manifest after extraction. In a checkout it checks the requested prerequisites without verifying the whole Git tree. Use a matching historical edition for a changed file. If the original cannot be recovered, identify the new version and report that comparison separately.

[Data card](../../docs/DATA_CARD.md) · [Source terms](../../SOURCES.md) · [Version verification](../../docs/RELEASE.md) · [Task definitions](../../docs/TASKS.md) · [Citation](../../CITATION.cff)
