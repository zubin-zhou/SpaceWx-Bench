# Does an update still help at the same false alarm rate?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

[Original alert design](DESIGN.md) · [Radius design](RADIUS.md) · [ROC table](results/roc.csv) · [Frozen decisions](results/frozen.csv) · [D3 orbit cells](results/orbit.csv)

## Reproduce

Start at the root of the extracted Alerts kit on Windows or Linux x86-64. Use a fresh CPython 3.11 environment. For an offline install add `--no-index --find-links WHEELS` to the first command with the matching files available.

~~~sh
python -m pip install --only-binary=:all: --require-hashes --no-deps -r requirements.txt
python -IB check.py fresh
~~~

In a source checkout run the same files from experiments/alerts, passing the original [Fractions ZIP](../../../kits/studies/SpaceWx-Bench-Fractions.zip) as the second argument to check.py after a new output folder. The archive digest is checked before extraction. For a different model, try the separate [Kp tutorial](../../decisions).

## One UTC day, one event

For Kp use the published eight-bin DAYTDF path under the joint printed and WMO cutoff 12:35 UTC on the preceding day. Compare its mean with its maximum as a score for any GFZ Kp reaching 5. The schedule stores both statistics times 24. For flares use integer percent scores at midnight for X1 or larger peak days, a proxy for severe radio blackouts. Compare the earlier slot cap with full access at that same deadline, separately for DAYDSF and DAYPRE combined with DAYTDF. Retain fallbacks and all 5,021 days per service. In 2020–22 Kp and the DAYDSF combination revert throughout. Ties on constant scores have no discriminatory meaning. A clock is evidence from an archive, not an observed receipt.

**Prospective ordering of inputs.** route.py first seals the full issue ledger and a historical policy for each score. The training threshold uses only 2013–19 issued scores including backups. The training alert share is 1%, 5% or 10%. Randomize on the boundary tie to attain that share in expectation. Do not use provider labels whose edition may postdate the forecast to choose a threshold. Never re-estimate from later outcomes. The later false alarms can differ. At 5% historical share in 2023–25, mean and maximum incur 43.27 and 46.47 expected false alarms. Independent checks reconstruct the rank cut directly.

**Retrospective discrimination.** At each fixed fraction of non-event days, traverse the empirical ROC curve. Interpolate a tied score group in expectation, including any zero-cost hits in descending order. No test-derived threshold is used to issue a forecast. Report expected hits, common expected false alarms and detection difference (new minus old in units of one). The deterministic columns refuse the entire next tie when it would exceed the budget. They generally underspend. Using Kp 5 itself gives 8 vs 39 hits on 139 storm days at 7 vs 77 false alarms. At 5% FPR both spend 47.85 false alarms for 31.925 vs 33.700 hits. At 10% the maximum detects fewer. An extra warning is not proof of better timing.

**Two uncertainties.** For the later two periods take the maximum absolute standardized departure over all 18 differences. Draw within-year calendar blocks of 28 and 56 days separately, with replacement including the short tail. Pair all services and budgets. Draws are seeded separately by block length and use a shared stream for each matching calendar. Of 10,000 draws, 9,998 and 9,997 have events in every comparison. The 95% bands use these common draws. All include zero. These are diagnostic intervals for discrete scores and sparse events. They condition on observed years and nominal label choices. They do not adjust for having examined previous results.

For D5 keep a common binary assignment to all contested or empty-catalog days. The clean comparison excludes these days. For the outer interval, bound each score's fractional alarms by using the largest possible negative group sizes with the smallest budget, and conversely. Subtract the two envelopes in opposing directions. Start from positives with known labels. For any number of uncertain positives, adding the smallest differences gives a lower bound and adding the largest gives an upper bound. Optimize these ratios over the common number of uncertain positives. These conservative bounds need not be sharp. The DAYPRE gain at 5% in 2023–25 stays positive even under these bounds, while its sampling bands include zero. The independent audit enumerates every assignment for the six disputed days in the 2026 period and checks both bootstrap families by sampling blocks directly. The clocks, labels and dates are shared with the previous studies.

## D3 distance support

Use the previous 24 h target roster and the reading-only 72 to 24 h contrast on sites where both readings and verification exist. Keep 72 h coefficients. For post-score grouping take the norm of the frozen Sun-centered JPL vector at the target midnight grid (nominal UTC plus 69.184 s in the archived TDB grid). Use 149,597,870.7 km per au. The tiny TDB offset approximation cannot change a group at the observed separation from the threshold. No geometry is fed to a predictor. The orbit table retains paired availability before verification. The point gain is old minus refreshed squared error in (km/s)², averaged within each orbit and then across eligible orbits.

| Spacecraft | Side of 0.5 au | Scored / scheduled | Positive orbits / eligible | Mean gain |
|---|---|---:|---:|---:|
| Solar Orbiter | inside | 129 / 172 | 6 / 6 | 3,804 |
| Solar Orbiter | outside | 220 / 350 | 6 / 6 | 2,167 |
| Parker Solar Probe | inside | 67 / 174 | 9 / 11 | 1,719 |
| Parker Solar Probe | outside | 126 / 644 | 9 / 10 | 1,082 |

On orbits supporting both sides, inside minus outside averages 1,638 and 809. Deleting one orbit gives ranges 281–2,382 and 221–1,216. Only 4/6 and 6/10 individual differences are positive. One Parker orbit has zero usable outer cases. Orbit phase, sensor coverage and target availability vary with distance. No claim of a radial law, representative missing speeds or independence across orbits follows.

The offline command checks these summaries from orbit totals. To rebuild them use radius.py with the extracted Fractions root, the restricted registered forecast directory, the repository root and a new orbit CSV. Pass that CSV then the first three arguments to geometry.py for a second reconstruction. These files require the original sealed evaluation and predictions. No private series is included.

## Attribution

Retain the embedded Fractions archive, its SOURCES.md and [data attribution](../../../docs/UPDATE-SOURCES.md). Code is MIT. Observations remain subject to provider terms. Credit NOAA SWPC, NCEI, Iowa State IEM, GOES and mission teams, NASA SPDF, GFZ Helmholtz Centre for Geosciences, Matzka et al. [Kp, CC BY 4.0](https://doi.org/10.5880/Kp.0001), and Giorgini and the NASA/JPL Solar System Dynamics Group [Horizons extracts](../../support/companions/horizons-vectors). The transformations are daily aggregation, target matching, grouping by radius and evaluation. No endorsement is implied.
