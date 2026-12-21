# Score a new forecast feed

The smallest example needs Python 3.11 and the two files `lossbook.py` and `outages.py`. No space physics, telemetry or model weights are involved.

## Two calls

Start with the three CSVs in [example](example). From the kit directory, issue a pinned prediction ledger first. This command has no verification input.

```sh
python -IBS lossbook.py seal example/calendar.csv example/releases.csv issued.json
```

The resulting SHA-256 identifies the exact bytes, including source digests. Save it independently. Later, use that value in the second command. Here is the hash for the unmodified example.

```sh
python -IBS lossbook.py score issued.json b1f58b9e7da04f3b628bbca5bfd4c0297d24553c12442f2ad76452b61b2c6fff example/truth.csv --lost A --lost B --budget 2
```

Two decisions predict the same outcome of 0. The protected reference predicts 3 twice. A predicts 1. B predicts 0. When both are missing the reserve predicts 4 twice. C arrived too late for either decision. If A alone disappears the forecasts are 4 and 0. If B alone disappears they are 1 and 1.

| Missing | Total absolute error | Reduction from 6 |
|---|---:|---:|
| Neither | 1 | +5 |
| A | 4 | +2 |
| B | 2 | +4 |
| Both | 8 | −2 |

Summing the two separate damages would predict +1. The interaction costs 3 because A can no longer substitute for B. The actual worst gains for budgets 0, 1 and 2 are 5, 2 and −2. No outcome is consulted when resolving the release order.

## Replace the files

One evaluation covers a single comparable scale. Use signed integer values throughout (e.g. thousandths of a unit). All columns are required, names and order are fixed, identifiers start with an alphanumeric character, times use UTC with seconds in `YYYY-MM-DDTHH:MM:SSZ` form. Use a fresh ledger filename.

| CSV | One row | Required fields |
|---|---|---|
| Calendar | A scheduled decision, including those without releases or later verification | `use,task,cutoff,target,reference,reference_at,reserve,reserve_at` |
| Releases | One forecast from a dated publication for one target | `release,issued,at_risk,task,target,forecast` |
| Truth | A verified target, shared across all uses | `task,target,verified,actual` |

* `task,target` identifies one outcome. For a window use its start as target time. A forecast is eligible when `issued <= cutoff < target`. Options are ordered newest first. Forecasts after cutoff do not enter. The IDs of a publication must agree across leads. There is one time and one risk flag per ID, with tied issues for the same target rejected. The adapter accepts exactly one decision per task, target and cutoff. For different services, run a separate calendar.
* `reference` is a fixed benchmark available by `reference_at`. `reserve` is always available by `reserve_at`, even if every eligible release disappears. Both must be known by cutoff. A protected issue has `at_risk=0` and ends the list once reached. Other issues have `at_risk=1`. The budget counts distinct changeable issues reached on the schedule, even without later verification. Missing truth never reduces that roster. A case without any changeable update is kept. A fully unverified calendar is rejected.
* `verified` is no earlier than the target. Primary outputs sum paired absolute-error reductions over verified uses. Positive means improvement. Divide by `verified` for the mean, and undo any common unit scaling. The all-scheduled interval sums worst bounds for unverified outcomes, so it can be conservative. A new ledger and a hash alone cannot establish honest publication times or guard against a model trained on future data. Record source provenance and defend the training boundary separately.
* `--lost` may be repeated. `--budget k` requests all budgets from 0 to k. Named queries work for arbitrary orderings without NumPy. Up to 14 changeable releases, envelopes use subset enumeration. Larger envelopes require NumPy (run `python -IB`, omitting `-S`) and consecutive release sets for every nonzero term in chronological order. Oversized coefficients and non-interval histories are rejected on that path. A null first loss of a positive gain means no crossing **within that budget**, not indefinite safety. The witness is chosen after seeing scores.

## Bridge to the scientific comparison

The full run exports a 17,532-use example to `checks/adapter` and compares every budget against the electricity calculation. It uses the same provider records through this generic interface, not another evaluation dataset. The primary solar rule instead changes its calculation when history disappears, a case that needs the separate lag-pair computation in `solar_history.py`. For fixed alternatives with arbitrary precomputed integer losses and signed weights call `outages.compile_choices` and `outages.query` directly. See [the mathematical contract](METHOD.md).

For a different solar model, use the [earlier prediction-only interface](../generalization/transfer/ADAPTER.md). It enforces the original solar task clock and roster. These adapters serve different questions.
