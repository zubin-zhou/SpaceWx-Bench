# When could checking a single target settle first place?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

## Status and scope

This secondary study follows the [fixed-width study](../../generalization/time-transfer/review/README.md). The D3 midnight results are known. Of 3,308 simulated verification outages, 443 lack two guaranteed winners. The largest width reduction settles 179, using just the 400 km/s policy settles 196, and the best possible single reveal in hindsight settles 262. On genuine gaps [a separate archive audit](../../generalization/time-transfer/parent-archive/README.md) found no admissible observation on the 52 missing R versus S dates at midnight. The D1 and D2 forecast results and the measured outcomes are also public. We have not computed the following interval sets, choices or cross-task reveal counts. Record the design first.

We ask two questions.

1. Can a curator tell, before retrieving a measurement, when **no** single measurement could establish both winners for any value within its range?
2. If a single recovery might work, can choosing directly for a ranking decision improve on choosing for width reduction? How sensitive is any improvement to a reference distribution and the task?

The tests concern restoring a previously hidden verification with all forecasts fixed. Original histories and later predictions can contain information about a hidden time. This is a retrospective audit, with no claim about forecast lead time or actual recovery probability. An early release of complete forecasts and the same values elsewhere in the archive makes these simulated tests unsuitable as a blind challenge.

## Population

No new fits. Use the [75-table CPU replay](../../support/reproduce/VERIFY.md) and its published model outputs. Keep three competitors in the stated order and use two backups for each task.

| Panel | Competitors | Backups | Missing target interval |
| --- | --- | --- | --- |
| D3 each of Solar Orbiter, PSP, later Solar Orbiter arc and PVO | R, S, M as in the [previous plan](../../generalization/time-transfer/review-design.md) | 400, last | [125,1000] km/s |
| D1 Wind | training-mean filled Ridge, strict Ridge, field-only Ridge | persistence, field-only with persistence backup | [0,100] nT |
| D2 Dst | native tree, strict tree, Dst-only Ridge | persistence, Dst-only Ridge | [−600,200] nT |

Use the primary source fits and the published completion rules. The D1 and D2 intervals are round sensitivity assumptions. Repeat both with twice the magnitude of both endpoints. No interval is a physical guarantee. Verify that the original labels under study fit the intervals. Halt the affected specification on any violation. No imputation for a missing verification.

* **Primary**: repeat the 3,308 D3 midnight verification masks. Compare an interval-length rule against both previous width and 400-only rules in number of new joint decisions and paired gain/loss counts. Keep the 91,882 other D3 daily-phase masks as a secondary check. Use the same represented-orbit weights and UTC starts, truncation and lengths as before.
* **Transfer of the procedure**: use each of the 671 measured D1 and 8,760 measured D2 grid targets as a start. Hide all measured targets in the half-open 7- or 27-day window from that time. Truncate at the end, retain singletons. Use uniform weights over all measured targets before masking. Analyze tasks and bounds separately. For genuine missing values, return to the full D1 grid with uniform weights and the previous 100 full D3 schedules including all hours pooled for each panel. Do not reveal an unmeasured value. D2 has no such gap.
* Report both window lengths by panel. Starts and schedules overlap heavily. As a check on the density of starts, for each length take the earliest measured target and then the earliest start at or after the previous window's nominal end until exhausted. These subsets are descriptive. Never treat counts from multiple starts or phases as independent samples.

## Certificate sets and selection

Require a strict MSE advantage exceeding 10⁻⁹ in squared units against both rivals under each rule for every remaining completion. One winner per rule is required. They may differ. Weights are fixed throughout. A candidate gap is rival loss minus nominee loss. Write it as a constant plus a linear combination of normalized hidden targets in [−1,1]. For a proposed reveal at h, let L be its current adverse endpoint and v the coefficient of this target. The new adverse endpoint for a normalized reading z is

`L + |v| + v z`.

For each pair of nominees, intersect the four strict linear inequalities in the same z with [−1,1]. This gives one interval, possibly empty, with ties excluded. Take their union. A nonempty result means there is some reading at h that would settle both winners regardless of other readings. Distinct strict winner pairs cannot overlap. If every candidate gives an empty union, record **impossible with one**. Disambiguate very small or boundary cases before declaring impossibility. Distinguish an initial certificate, a nonempty set, success in hindsight and success from a preselected target.

* **Length** selects the candidate with maximal fraction of its admissible interval in this union. This is optimal under a uniform design measure for the revealed value. It is not a forecast distribution.
* **Empirical** uses the fraction of still-visible verification values on this panel and schedule that lie inside the candidate union. If none are visible use length. This is a sensitivity analysis. Storm and quiet times can have different distributions.
* Break ties by larger length, larger two-policy width reduction and then earliest target. Use absolute tolerance 10⁻¹² for fractions and relative tolerance 10⁻¹² for width. The width rule and separate first- and second-policy rules keep their original tie-breaking by earliest date. Include the exact expectation of a uniformly chosen disagreement (all concealed dates if none disagree), and the best success after seeing all readings.
* The new rules use information unavailable to the original width rules, namely the observed gaps from **outside** the mask. They cannot use the hidden results for selection. Generate and seal choices for the whole study before scoring. The selector takes only fixed predictions, weights, clocks, the visible labels and the unknown positions. Reject nonfinite or out-of-range visible labels. Check invariance to changing withheld readings or removing them from the input. Keep the chosen keys and conditional ranges locally. Publish aggregate counts, test results and digests only.

## Checks and interpretation

Verify the equivalence of the interval test and direct worst-case substitution for each possible reveal of a measured value, including all alternate phases and task transfers. Check subset counts against the earlier study. Test exact or higher precision strict-boundary cases, duplicate methods, a single hidden target, no variation, empty sets, disconnected unions and equality at range endpoints. Independently cross-check the structural test on all primary unresolved starts and all genuinely missing panels. Keep any failures.

Report the number of initially unresolved windows, structural impossibility, the number for which some reveal actually suffices and the realized new guarantees for each selection rule. A guarantee must always agree with the original full measured winner. For real gaps report potential only, including whether one recovery could possibly matter in each schedule. Do not infer that a qualifying observation exists. A null result, a reversal on a different panel or sensitivity to reference mass must be retained. No chosen rule will replace the width objective in the original release.
