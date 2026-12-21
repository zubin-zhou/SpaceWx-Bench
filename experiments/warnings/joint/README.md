# Can one delivery history overturn several results?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

At a fixed cutoff, withholding a whole report can change multiple forecasts. The same release must be either present or absent at every affected comparison. This extension checks that requirement, tests an online decision rule and measures sensitivity to the archived verification field.

Verified outputs and ZIP · [Initial design](design.md) · [Post-result checks](sensitivity.md) · [Proof and entry guide](METHOD.md)

## Verify the timing results

Use CPython 3.11. Run from the extracted Joint ZIP, in a short writable path. Leave the inner `inputs.zip` closed. The standard library suffices for these two checks.

```sh
python -IBS enter.py example.json reverse --verify reverse.json
python -IBS replay.py timing
```

The example has two leads. Either sign can be flipped by delaying one report. Reversing both is impossible. The second command checks 32 real scenarios and writes six results plus a receipt. Open `timing/joint.csv`. The `radio_3542_reverse_all10` row must contain 209 under `max_separate` and 230 under `minimum`. A blank minimum with status `impossible` means a proof rules out every schedule. For a witness, look up the same key in `certificates.json`.

To work from the source checkout instead, obtain the [matching numerical archives](../../support/companions) and run `python -IBS archive.py MAIN MATERIALS inputs.zip` in this directory first. Replace MAIN and MATERIALS with the two checkout roots. The exact paths, revisions and hashes are in [inputs.json](inputs.json) and [design.md](design.md). Repackaging checks all 15 input members. The one-download route needs neither checkout.

## Reproduce all follow-up tables

In a fresh Python 3.11 environment on x86-64 Linux or Windows run

```sh
python -m pip install --only-binary=:all: --require-hashes -r requirements.txt
python -IB replay.py complete --full
```

Use an unused output directory for each invocation. Installation can use a local wheel cache. No network, GPU, optimizer or external observation service is needed to replay the data. A successful run checks the 30 files listed in `expected.json`, including prediction seals and numerical cross-checks, and writes `complete/complete.json`. The independent calculation uses separate archive joins, vectorized as-of masks, a second weighted median implementation, a scalar knapsack check that ignores the solver's prices, and a separate search over contiguous interruptions.

| Question | Read first | Scope |
| --- | --- | --- |
| Can all signs change together? | `joint.csv`, `marginal.csv`, `margins.csv` | Reversal under a common delay pattern and protection under any remaining delays. |
| Does the shape of the interruption matter? | `outages.csv`, `two_episodes.json` | Minimum duration in calendar days, distinct from number of individual files. |
| Do tiny gaps or different scoring labels explain it? | `thresholds.csv`, `shared_witness.json`, `ranges.csv` | Two effect sizes, a common verifier choice, robust and relaxed limits. |
| What can a decision-maker actually issue? | `calibration/decisions.csv`, `performance.csv`, `policies.csv` | Six quarter-grid policies plus published controls. All 1,004 dates per lead. |
| What does the split add? | `split.csv`, `control_differences.csv`, `expanded.csv` | Conditional on the observed paths. Each alignment and width has its own simultaneous family. |
| Which labels differ? | `verifiers.csv`, `overlap.csv`, `common.csv` | Compare different products and editions of the same product separately. |

For the full input and timing definitions see the original [paired study](../../updates/increment/protocol.md), delivery rules, [bulletin analysis](../../updates/arrival/protocol.md) and [DAYIND follow-up](../../generalization/radio/curation.md). We reissue published fixed models and replay the new sequential rules. A full raw-data reconstruction depends on the versions identified in the original studies.

## Interpretation

* A different sign can require different reports to be late. Making all ten radio increments positive at once takes 230 files at a 3,542-second cap. This is a worst-case result conditional on archived scores. One outage cannot do this. Two episodes take at least 892 calendar days in total.
* The agreement split improves on a lead-specific online blend by 0.517 sfu at 45 h. It has no clear advantage over the fixed half-trend or a strong regression with guidance. It does not consistently win across leads.
* For 995 common target dates the evening report and the quarterly verifier disagree 13 times. The first and last DAYIND readings agree on all 993 matched dates. No marginal sign among the 24 specified contrasts changes over the observed field choices. Missing historical editions and actual receipt times remain unknown.

These exploratory designs followed inspection of earlier results on the same dates. The uncertainty bands do not cover question selection, unobserved versions or repeated training on new weather histories. The tests are author-run.

## Attribution and reuse

The software uses the [project MIT license](../../../LICENSE). Input observations, bulletins, predictions and data terms remain with their providers. See [project attribution](../../../SOURCES.md), [radio sources](../../generalization/radio/sources.md) and [space weather products](../../../docs/UPDATE-SOURCES.md). Credit NOAA/NWS SWPC, NOAA NCEI, Iowa Environmental Mesonet, GFZ, GOES and the Canadian solar radio flux program at Penticton (National Research Council, Dominion Radio Astrophysical Observatory and Natural Resources Canada). Use research scenarios only. No operational recommendations are made.
