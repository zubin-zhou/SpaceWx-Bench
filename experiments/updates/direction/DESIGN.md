# Do direction-based forecasts benefit from continued learning?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Scope fixed on 15 December 2026 for the final verification of two **post hoc** controls. Both their directions and numerical results are already known. The rule without fitting originated in a review of the released data. We implemented it from the description. After seeing how often it agreed with the adaptive forecasts, we selected a second control that freezes the estimated weights. The choices and periods do not constitute a prospective test.

## Calendar and inputs

Use only the reports, date fields, fallbacks and verification already included in the earlier delivery study. No change of observations, labels, release assumptions, thresholds or data cutoff. The latest project ceiling is 13 December 2026 at 15:09:54 UTC. Earlier locks still apply. The original decisions and weights and the 81 daily loss contrasts stay fixed. Use every date from 1 January 2024 to 30 September 2026 inclusive. Each of the three leads has 1,004 targets at nominal 20 UTC.

For k = 1, 2 or 3, take the decision at 23 UTC k calendar days before the target (21, 45 or 69 h). Look up the report for that decision date. A report is available no earlier than the later of the end of its issue minute and the archive time. If the current pair is absent, every policy uses the latest eligible previous observation within seven days, or 100 sfu if none. With a current pair, x is its observation, f its prediction. The trend is x minus the observed value from the report k days before the **decision date**. Missing trend, zero trend or f equal to x gives the neutral group.

## Four weighting policies

Outputs are x + w(f − x).

* The global policy C chooses w from 0, 1/4, 1/2, 3/4 and 1 using unweighted absolute loss on earlier eligible pairs for this lead with targets from 1 January 2023. Feed back the RSGA observation only when its target time and publication are both strictly earlier than the decision. Resolve ties by proximity to 1/2 and then smaller weight.
* Policy D learns separately on pairs whose forecast change and observed trend agree or disagree in sign. Use C for a neutral input or empty group.
* **Fixed** uses 1 for agreement, 0 for disagreement and 1/2 for a neutral input. It was chosen after reviewing the results. It uses no feedback or fitting. It differs from D in both the group weights and the neutral fallback.
* **Frozen** takes D's entire three-weight mapping, including the global weight, just before the first test decision for each lead. Hold all weights and the choice of default for empty groups fixed thereafter. Inputs change daily. At the first decision, all groups have past examples. This controls for the initial fit and isolates the subsequent updating of this particular map.

Seal decisions before joining DSD outcomes for scoring. Each comparison uses all 1,004 paired daily absolute errors (sfu), including joint fallbacks. The summary sign is first loss minus second loss. Report MAE and identical forecast counts by lead and year (2026 through September only). Decompose Fixed minus D by agreement, disagreement and all other days, dividing each sum by the full calendar size.

## Retained families and checks

Keep all original families and historical results. Verify the previous 81 contrasts, then add Fixed minus D, C and midpoint for each lead (90). Finally add Frozen minus D for all three leads (93). Use the largest family for the final policy interpretation. Do not select the tightest bands across versions.

In each family, align by target or decision date. Within years use nonoverlapping 28- or 56-day blocks from 1 January. Keep partial blocks. Use 10,000 shared multinomial draws with replacement within each year and the original NumPy seed 151201. Preserve the original block counts, including all partial 2023 blocks for decision alignment. Recompute denominators. Use the 0.95 quantile of the maximum absolute centered deviation divided by each contrast's bootstrap standard deviation (sample SD, exclude SD ≤ 1e−12). Keep constant estimates with blank bounds. Report each setting separately. No band corrects for choosing questions after seeing the archive, and no equivalence margin was specified.

Independently reproduce all 3,012 decisions and the estimates and simultaneous bands for 81, 90 and 93 contrasts under four resampling choices. Check dates, ties, lags, missing pairs, delayed feedback, prior-only fitting, stability of frozen weights, key uniqueness and tampered inputs. Retain losses and annual reversals in full. Freeze scientific scope after cross-platform checks. Do not apply fixed-submission delivery certificates to an adaptive path or call a post hoc rule a new operational service.

## Implementation note, 15 December 2026

Independent verification caught a wording error in the initial description and in a comment in the previous comparison code. The calendar formula and committed results are unchanged. The three decision calendars start on 31, 30 and 29 December 2023. With 28-day blocks counted from 1 January, days 363–364 and day 365 fall in **two** blocks. Both enter the shared draw. Only the latter contains a 21-hour decision. There are 39, 40 and 40 nonempty decision blocks by lead, out of 40 in the union. With 56-day blocks, the 2023 dates form one block and its draw multiplicity is always one. There are 20 nonempty blocks per lead. Target alignment has 38 or 19. The earlier text incorrectly implied a single 2023 block at both widths. We changed the check and this explanation to match the original per-year arithmetic. No observations or published estimates were changed.
