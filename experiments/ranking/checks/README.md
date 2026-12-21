# Checks for Appendix O

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Appendix O is in the [task protocols](../../../paper/Protocols.pdf). The [current paper](../../../paper/README.md) has separate numbering.

[Start with a model](../../../docs/START.md) · [Design](DESIGN.md) · [Release clocks](../../episodes/OUTAGES.md) · [Original experiments](../../linked/README.md) · [Sources and credit](../../episodes/CREDIT.md)

Use the intact repository. From this folder run **python -B verify.py** in CPython 3.11 with NumPy 2.2.6. The script uses a temporary folder and requires neither internet nor an accelerator. Keep Python assertions enabled. For persistent tables run the following in order with fresh output names.

~~~sh
python -B audit.py recomputed inputs --profile
python -B compare.py recomputed
python -B mask/summary.py mask/data pooled
~~~

The first command unpacks [the input study](../../../kits/SpaceWx-Bench-Decisions.zip), builds decisions, checks published and greedy witnesses, recomputes exact optima and replays delay scenarios. Omitting **--profile** skips fresh exact optimization for the 300 budget profiles and checks against the stored solutions. The last command starts from additive block statistics. No command above trains a network.

## Rebuild the offline learning tables

Run **python -B rebuild_inputs.py** here. The script regenerates D4 and D5 from the [learning snapshots](../../updates/learning/snapshots.py). It rebuilds the D6 and combined KP calendars from the [decision study](../../../kits/SpaceWx-Bench-Decisions.zip) and [public assembly code](../../linked/feeds.py), including every eligible Kp fallback. It checks each uncompressed CSV against the released package, and verifies the protocol, model and OMNI2 pins. A matching CSV is sufficient across different compression libraries. Restricted scalar observations stay with each user.

## What can a shortcut settle?

* [Budget grid](results/greedy.csv) uses 270 Kp and 30 F10.7 profiles, eligible order, caps of 1%, 5% and 10% rounded down and five run limits. The gate is strictly positive improvement. Read indices as zero-based positions in the matching task, period and clock [roster](results/rosters.json). Use the key to join [original curves](../../episodes/results/grid/curves.csv). Kp units are Brier reduction × 1,000. Solar flux uses MAE reduction in sfu.
* The sum of lead-specific minima is a lower bound. Replaying the set chosen by summed isolated losses gives a feasible upper bound. A positive lower bound certifies success. A nonpositive upper bound refutes it. On Kp these settle 95 and 87 respectively. Among 88 unresolved profiles, recomputing marginal damage after each feasible addition and keeping the best prefix finds 36 of 49 failures. Thirteen failures escape this search. Of 39 passes, 14 have direct fallback and linear damage. The remaining 25 need stronger evidence than this screen. On solar flux the lower bound settles 29 of 30 passes. The greedy method consumes the shared information too.
* [Timing](results/timing.csv) measures a batch of 15 budgets per compiled panel in one internal run. Timed calls include witness checks. Peak traced allocations come from another call. This excludes archive parsing, compilation and untracked memory. Exact methods reuse work across caps. Avoid extrapolating speed ratios. **test_identity** in [audit.py](audit.py) gives two small counterexamples for records which lose sharing or irrecoverable order. Losing a redundant ID column alone need not matter.
* [Chronological comparison](results/transfer.csv) recalculates 135 policy settings with a fixed reference. Choose on 2025, grade the chosen rule on the 2026 period with the shared objective. Look at negative outcomes as well as threshold passes. Both shared and separate selectors pass the same 29 settings, with 12 and 7 negative gains respectively. Overlapping settings do not provide independent trials. See [the choice design](../../episodes/CHOICE.md).

## Delivery sensitivity

[Scenarios](results/delays.csv) use the matched full backup chain in two periods and three clock conventions. Delay at most 5% of reports in at most two runs. Use each report's eligibility plus the indicated hours. **restore** selects the affected slots in nominal order and permits reuse at the later of the report's eligibility and the nominal slot immediately after its run. **lost** suppresses the report for all uses. This operationalizes catch-up in the design without inferring a receiver queue. Each minimum has its own witness, replayed against all uses. At 24 hours all six minima are positive. At 36 hours three turn negative. The recovery and permanent minima coincide here. These scenarios are retrospective sensitivity tests, with no receipt logs or estimated probabilities.

## Does a constant position cue explain the Dst result?

[Primary bands](mask/results/primary.csv) · [Descriptive strata](mask/results/strata.csv) · [Warnings](mask/results/warnings.csv) · [Receipts](mask/data/receipts.json) · [Training inputs and rights](../../episodes/STORMS.md)

M retains all S summaries and turns on both last-position flags, keeping standardized Dst at zero. L also exposes the reading. Positive SM and ML mean reduced Brier loss × 1,000. Both 28- and 56-day simultaneous intervals use 10,000 draws for the 12 contrasts. Every S to M interval includes zero. M to L improves next-day presence by 9.31 and 2.76. The recent entry contrast also clears zero, while both 6–30 hour entry contrasts remain uncertain. Warnings use previous-year thresholds. Period labels include the first calibration year, so warning tests cover 1994–96 and 2023–25. Their counts are descriptive.

The 24 M weight files omit individual predictions. With pinned local OMNI2 annual files and PyTorch, run **python -B mask/replay_mask.py CACHE** to check all annual M Brier scores on CPU. See [original refit instructions](../../linked/TRAIN.md) to generate ORIGINAL (S and H) and LAST (L) checkpoint folders with 1993–96 and 2022–25, seeds 11, 37 and 71. Use absolute paths for CACHE, ORIGINAL, LAST, NEW and AGG below and keep all local derivatives private.

~~~sh
cd mask/training
python -B mask.py CACHE LAST NEW cpu -
cd ..
python -B grade.py CACHE ORIGINAL LAST NEW AGG
python -B summary.py AGG estimates
~~~

The training folder preserves the exact files hashed at fit time. The grading folder restricts the independent convolution and hit comparisons to the original head, and adds M to its evaluations. Batch permutations must match. S, L and H checkpoints were reused. New fits may vary with numerical libraries. Our internal compute used Python 3.10, NumPy 1.26 and PyTorch 2.4.1. All findings concern previously examined historical records and the stated models. The checks establish computational reproduction within the project.
