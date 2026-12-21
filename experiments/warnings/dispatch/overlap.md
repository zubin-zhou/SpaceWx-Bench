# Shared sources in a two-center comparison

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Follow-up to the dispatch evaluation after its outcomes and availability were known. [Shambaugh (2026)](https://arxiv.org/abs/2610.15213) already compares Ap forecasts from Australia's Bureau of Meteorology and US RSGA. Strong reported agreement for a different field, F10.7, motivates a dependence check for the forecast values we actually use. The data cutoff, raw hashes and source rules stay fixed.

On every period and lead, count all eligible pairs of Ap values for `printed` and, where defined, `both`. Use the strictly pre-midnight decision and the inclusive 23:45 cutoff. Count equal and unequal contemporaneous predictions on the same target. Also count equal and unequal values on every decision where the current Australian forecast is unavailable and both a previous Australian and current US forecast are available. Separate the contribution of the fixed 10 Ap fallback. Include zero support. Check that these disjoint components recover the changed count of the previously scored service.

For a filing-level check take dates addressing three in-period targets, irrespective of the decision deadline. Count complete pairs and identical triplets. Omit boundary dates with out-of-period cells. These frequencies concern observed point forecasts. Neither agreement nor disagreement proves common production, independent inputs, or statistical independence. Distribute only aggregate counts.
