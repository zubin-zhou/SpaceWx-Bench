# SpaceWx-Bench · What must a forecast archive keep?

**Code checkout.** [Get the two numerical archives and a checked copy of this directory](../../docs/REPRODUCE.md) before running the studies. The three-file toy runs here as supplied.

A release can be today's update and tomorrow's backup. If two services look identical in every test that removes a **single** release, do they still agree when two releases in a row go missing? Try [the offline explorer](Explore.html) or [the two-decision example](TOOL.md). No provider account or network is needed.

On one GB electricity schedule every decision retains a real past forecast. Withhold the same 146 publication dates from two versions of the replacement service. Relative to a protected lagged alternative, a feed that recovers by the next day still saves **19.18 MW**. A feed that permanently loses those releases costs **4.94 MW**. The dates maximize the latter cost on this record. The same 10% rule does not give opposite decisions in 2023 alone. The budget and two-day cap are a stress test, not an estimate of reliability.

The benchmark covers six space-weather tasks. This kit isolates two questions about reusable records. It revisits solar radio forecasts in five US and Belgian panels, then tests the same evaluation principle in electricity. GB demand is an external challenge, outside the six-task ranking. Read [all results](RESULTS.md), [the proof and scope](METHOD.md), [the file dictionary](FILES.md) and [source conditions](RIGHTS.md). The previous six-task offline kit remains unchanged.

## Three ways to use these records

1. **Check the central example.** In the extracted kit, run the following read-only command with CPython 3.11. It verifies both data archives, recomputes the two-day bound directly from the published numerical series, and checks the two neighboring permanent-loss sets in each solar calendar. This fast path verifies the supplied solar sets. The full run also proves their optimality.

```sh
python -IBS quick.py
```

Expect 16,027 scored uses, 44 gaps and the two measured gains 19.1781 and −4.9415 MW. The separately optimized gains are 12.2276 and −4.9415 MW.

2. **Bring your own model.** Replace the three files in [example](example) following [TOOL.md](TOOL.md). Separate a clocked calendar from arriving predictions and publish a candidate digest before opening verification. Test your own absent releases or a range of budgets. Scores are for a specified reserve and comparator. A hash does not establish real receipt.
3. **Recompute all analyses.** Use a new CPython 3.11 environment on x86-64 Linux or Windows. Example for a shell with an activated environment follows. The install requires a wheel source unless the dependencies are already available. Both study runs then work offline. To supply local wheels add `--no-index --find-links WHEELS` to the install command.

```sh
python -m pip install --only-binary=:all: --require-hashes -r requirements.txt
python -IB run.py result
```

Use an output directory that does not exist. On a machine with the system IANA time zone database add `--zoneinfo` for an independent London calendar. The receipt is the SHA-256 of `verified.json` and should match `expected.json`.

```text
dd6d1a4d1f69bd616feb8112d529f61397f38296cd5d8ba2961d2d11c67052bb
```

`result/checks/adapter` contains a full CSV example. `result/checks/audit.json` records numerical coverage. `result/years/same_loss.csv` lists the dates of the shared-loss example. To regenerate the offline page separately use `python -BS viewer.py another.html`. It contains no external scripts. The earlier source study and individual historical providers need not remain online for these comparisons.

## What was fixed when?

| Record | Stage |
|---|---|
| [SCOPE.md](SCOPE.md) and [scope.json](scope.json) | Domain order and historical ceiling before retrieval |
| [DESIGN.md](DESIGN.md) and [lock.json](lock.json) | External objectives after inspecting structure and before scoring |
| [seal.json](seal.json) | Candidate versions, clock checks and fallbacks before external errors |
| [CORRECTIONS.md](CORRECTIONS.md) and [choices.json](choices.json) | Invalid empty join, corrected validation, then frozen decisions before test scoring |
| [FOLLOWUP.md](FOLLOWUP.md) and [mechanism.json](mechanism.json) | After the primary comparisons, before mechanism checks |
| [TIME.md](TIME.md) and [time.json](time.json) | After pooled mechanism results, before the partition checks |

These are local chronology records. The solar comparisons extend known findings on already inspected outcomes. The GB archive was chosen for provenance and format. Dates known to have incomplete measurements remain in the schedule. Earlier archive cutoffs and editions are unchanged. No externally certified arrival times, random assignment, future holdout or independent community evaluation are claimed.

## Credit

Contains BMRS data © Elexon Limited copyright and database right 2026. [Licence](https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/). Retain this attribution and require it in further sublicences. SpaceWx-Bench, scientific use. SIDC, RWC Belgium, Royal Observatory of Belgium, [source archive](https://www.sidc.be/spaceweatherservices/managed/services/applications/archive/). Keep [source terms](RIGHTS.md) and [solar notices](solar/SOURCES.md). The [MIT licence](LICENSE) applies to the code.
