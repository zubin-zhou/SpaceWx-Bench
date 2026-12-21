# Which constraint certifies the sign?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

After examining the precision study's initial whole-file and individual-cell extrema, the 2026 second-by-second trace and the ten marginal examples where only the former give a strict sign, add a control between those two extremes. Keep the entire existing design and both clocks. Do not change any units or times.

Impose one timing decision per file per forecast **target UTC day**. Thus eight Kp bins on the same day use a common decision but tomorrow's forecasts from that file may have a different time. Compare this relaxation with grouping just by file and with the original per-cell relaxation. For the flare task the relaxed grouping should leave the cell endpoints unchanged. Require the following nesting in all 96 comparisons. Independent cells must give the widest or equal range, common delivery within a day the next widest, and a single clock for the entire file the narrowest or equal. A strict sign requires either a positive lower endpoint or a negative upper endpoint. Report all 96 outcomes and both directions. No claims of independent experiments, a new test or receipt time.

For clarity also flag strict sign reversals among adjacent NCEI seconds for each effect. Group the actual single-file contributions at each such transition, verify the integer sums, and report all transitions, not just those with a reversal. This report is exploratory and uses no new data. Every result is conditional on the archive evidence available by the original cutoff.
