# Why can two targets or periods favor different updates?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

These are **follow-up diagnostics**. We have seen the main [scores](protocol.md), including the long-run and recent Dst rankings, all four coverage cells, the opposite ordering of the two binary targets for the tree and the attention mean, the linear exception and the [single-stream results](choice.md). Keep all prior results. Do not change, calibrate or refit any learner. Inherit all archive limits and timing assumptions.

## Change the question, hold predictions fixed

Use the same Dst threshold, −50 nT, for the two day-long outcomes. Let E indicate a new index entry and O indicate at least one disturbed hour. E ≤ O by construction. C = O − E is a disturbed window with no new entry. It may include a return below the threshold after a short recovery. A new entry can occur in a window which begins at the decision. Separate an entry from a physical storm onset.

For each of the three issue pairs and the tree, linear fit, mean attention prediction and individual seeds, compare adding D with adding W at the same new decision. Score both forecasts fitted for E against both labels. Repeat with the forecasts fitted for O. In particular, if `g(q,y)` is the D-minus-W Brier gap using fits for q and outcome y, then

`g(q,O) − g(q,E) = −2 mean((pD_q − pW_q) C)`.

Average the two orders of switching fit and label. Together they sum to the observed difference `g(O,O) − g(E,E)`. This separates a change in the answer key from a change in fitted probabilities. Cross-scores are accounting diagnostics only. Do not present them as well-targeted predictions.

For each case distinguish a recent disturbance anywhere in the 24 Dst inputs ending at the new issue minus two hours, and no such hour. This variable might be withheld in the W condition. These are **outcome diagnostics**, never gate features. Retain all windows. Report how many C windows each stratum contributes, the gaps and the additive label terms. For a 24 h end lead with no such hour, any C window must include a disturbance at the unobserved hour just before the window in its lookback. Check that implication directly. Report results for all windows and the disjoint 00 UTC set.

Also check order violations of `pE ≤ pO` for **every view**. For a violation replace both probabilities by their mean, within the same view. This Euclidean projection is a label-free operation. Check that the sum of the two Brier losses never increases and report both individual changes and the projected D-minus-W comparisons. Enforcing nesting cannot guarantee improvement for either target separately. Report all years and periods as before.

## Apply earlier missingness to later measurements

A shift in archive completeness is a possible contributor to the change in Dst ranking. To assess plausibility, keep the later targets, measured values, older history, annual fitted models and deadlines fixed. Use the 48→24 h tree comparison, with all four targets. Apply every 1975–96 hourly solar wind validity record to every 1997–2025 test year and separately January–September 2026. These eras were fixed in the original experiment. All imposed masks predate all treated decisions. Their use is artificial. No exchangeability, instrument failure, random missingness, or stable missing-data response is assumed.

For each target `v` and each of 22 donors, align by UTC hour from the beginning of the year. Use only donor validity over the 24 hours starting `v−49` and ending `v−26`. The last referenced observation in a leap year is still within the first 365 days. Withhold each **new** solar wind cell missing in the corresponding donor channel. Preserve every pre-existing gap. Carry no donor level, index, forecast or outcome. Leave the retained 48 h history and the entire D comparison alone. Include a negative control with an all-available donor. A no-change intervention must return the original score.

Record the number of newly hidden cells, affected issues, fully absent new windows, the original score, the masked W score and the unchanged D score. Also evaluate a fixed return to the old forecast if **no** new W measurement remains. Apply this rule on the unaltered calendar too. Keep the original issued predictions under natural gaps as the reference. For each donor and year report the result even if a modification hurts the hypothesized explanation. Summarize separately for 1997–2009, 2010–22, 2023–25, 1997–2025 and the 2026 prefix. Define an equal-donor comparison by averaging losses for the same case before taking the RMSE of a point forecast. This does not treat repeated outcomes as new test subjects.

Use paired 28-day within-year resampling conditional on the fitted models, periods and exact donor library, with 10,000 draws as in the main study. Include resampled years and deletion ranges when available. Give descriptive ranges across donor records. Assess the availability shift relative to the original W predictions on the common support. A reproduced sign change would establish sensitivity to this input removal, not a causal explanation of the historical change. Overlap between historical donor years and the training eras does not supply independent replications.
