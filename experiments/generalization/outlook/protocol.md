# Can a service act three full days before a storm day?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

## Scope and prior knowledge

The evening geomagnetic forecast and the twice-daily bulletin in D4 do not give a full 72 h before the **start** of a day. Keep that absence in the three-hour data. Add a different task, predicting maximum numerical Kp over the eight UTC bins. On the [NOAA 27-day outlook](https://www.spaceweather.gov/products/27-day-outlook-107-cm-radio-flux-and-geomagnetic-indices), use the explicit largest daily Kp only. A daily maximum cannot identify which bin will contain it. The maximum of a predicted trajectory need not have been designed as a prediction of the maximum. This comparison tests specified uses of the archived numbers.

Use only the earlier frozen archive range and labels. The cutoff is 2026-12-13 15:09:54 UTC. We already saw the D4 and seven-cycle results, outcomes, provider descriptions, a format example, and the weekly transmission inventory, row counts and date anomalies. This design precedes linking the weekly predictions to D4. It is a follow-up analysis of public data. No fitting, selection of the best action rule for a test population or claim of observed economic savings.

## Eligibility

Use all UTC days of 2023–25 and January–September 2026 separately. For a target day T, decisions are at T minus 72, 48 and 24 hours, where T is 00 UTC. Use midnight itself as the cutoff, including equality. Actual issues are older. No forecast of part of an already started day.

Retain every FXXX05 KWNP WEKOUT transmission in IEM between 2022-12-01 and 2026-09-29, keyed by member name and content hash. Require exactly 27 valid, dated consecutive values from the Monday printed in the table heading. A later printed or WMO time can be a correction. Do not relabel its dates. Do not use an edition before **both** times. Among covering messages use the latest table week then latest eligible WMO time, then printed time, with unique editions. Retain distinct copies of the same values. Never infer a preceding release from a later copy. A stricter variant takes the first eligible transmission of that table week. A separate clock check ignores WMO timing only for an edition's eligibility and orders eligible messages by table week and printed issue time. This last clock is a diagnosis of archive backdating, never the primary service.

For each of seven nearer-term cycles keep the NCEI D4 and evening trajectory together across all eight bins. Require the scheduled slot, printed issue and HTTP modification to have passed. Choose the latest scheduled eligible cycle at the decision. In the clock sensitivity use scheduled and printed times only. None of the clocks proves receipt by a customer.

## Daily policies and metrics

1. Weekly only, using the declared largest Kp.
2. Short only, taking the maximum of the selected trajectory. This policy has no reported value at 72 h by construction.
3. Combined, using short if available and otherwise the latest eligible weekly forecast. This is a product priority, not necessarily the newest print time.
4. Carry, as combined but freezing the weekly line at the 72 h decision.
5. Constant 3, also the common full-service fallback for no file. It issues no alerts. Report direct support separately.
6. Whole-number sensitivity for the combined policy, rounding its numerical maximum to nearest integer before scoring. Keep the definitive GFZ verifying observation unchanged, including its thirds.

Report each policy, source reuse, age, daily MAE and all cells of Kp at least 5 verification. The event is a numerical threshold, not the official alert status. Score combined against each other policy on full and common direct support. Contrast consecutive combined decisions on identical calendars. Record the day-pattern distribution, including the identities of repeated editions. Account separately for an update that changes only the source and one that changes the value. Score changes in integer thirds. Retain the alternative estimated NOAA series for sensitivity under the primary clock. The primary comparison is the effect of including the 72 h decision in the irreversible warning rule below. No daily score changes the three-hour comparison.

## One action per target day

For each of the following rules record a single first action at 72, 48 or 24 h, or no action. These are stylized decision problems. They have no deployment thresholds.

* Always act at 72 h, or never act.
* Act at one specified deadline only if combined is at least 5 there, one rule per deadline.
* Act at the first positive combined decision, or skip 72 h and act at the first later positive combined decision. Their paired difference isolates the added early opportunity, holding the later information fixed. Separately use only short forecasts for the first positive decision.
* Require a second positive combined decision. Compare with requiring two positives from **different file identities**, including the product type. They need not be consecutive. Copies may share information. Distinct files do not imply independent evidence.

A damaging day without action costs one. Action costs c even on a hit. Action on a damaging day leaves an additional 0, d/2 or d of the loss at 72, 48 or 24 h, respectively. Thus total cost is misses + c times all actions + d times (hits at 24 h + half the hits at 48 h). Each rule has a plane over the unit square in (c,d). Report all coefficients and exact regions minimizing cost among this fixed menu, preserving equivalent policies and boundary ties. This is a descriptive comparison using realized outcomes. Areas are geometric, not probabilities. Highlight c=1/5, d=1/2. Report c in {1/20, 1/5, 1/2} and d in {0, 1/2, 1} separately. Compare each rule to first positive from 48 h. Show the decomposition of early gains into extra actions, misses prevented and actions advanced. Also compare the two second-positive rules directly. Record both the no-change cases and reversals, including sign sensitivity to deleting one year or one 28-day block.

Use paired 28-day target blocks restarting on January 1, including the last short block. Draw the original number of blocks with replacement 10,000 times with seed 141272 (fresh generator per period). Use descriptive 2.5 and 97.5 percentiles, requiring at least two nonzero blocks and 95% valid draws for ratios. No multiplicity or model estimation adjustment. In the short later period also report the January 28 onward subset so that no weekly table or daily product can contribute to both temporal panels. An independent calculation will check identities, decisions, score totals, action regions and interval construction. Expose keyed submission and blank-label template tools for the daily task.
