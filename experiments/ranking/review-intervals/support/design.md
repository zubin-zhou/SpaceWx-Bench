# Is there a record at a time that could decide first place?

This follow-up uses the [one-reveal decision design](../design.md). We have seen the decision results, the versioned NASA SPDF directory, the HTTP metadata and a CDF dictionary. We have not inspected the selected daily Solar Orbiter samples. Fix this screen first. The separate [midnight AR check](../../../generalization/time-transfer/parent-archive/design.md) is closed. Its two-competitor contrast and 52 missing times remain unchanged.

## Selection

The previous exact check found 16 of 100 D3 schedules in which one recovered label could **add** strict guarantees under both fallback policies among R, S and M. All are Solar Orbiter daily phases other than midnight. Include **every** unverified target whose conditional winner intervals are nonempty in these schedules, regardless of reference mass, likely effect, file availability or which service might win. These are 40 distinct hours on 27 dates. All other hours fail the mathematical screen or belong to schedules already settled.

For each target pick the nearest measured time on the same orbit and UTC phase, breaking ties earlier. There are 40 distinct controls. Use exactly the [Solar Orbiter COHOWeb](https://omniweb.gsfc.nasa.gov/coho/form/solo.html) parent plasma product, SOLO_L2_SWA-PAS-GRND-MOM. Among the 53 distinct days in the union, 49 have a dated v02 CDF in NASA's SPDF listing, totaling 267,463,032 bytes. Four unlisted dates contain seven candidate hours. A download error or changed digest does not count as an unlisted date. Retain the cutoff 2026-12-12 15:28:13 UTC. Pin names, sizes, modification times, ETags and acquired SHA-256 digests. No substitute instrument or date shift.

## Endpoint

This is an **upper bound on archive support**, not a verification study with new labels.

1. Use TT2000 Epoch to count records from the start of each target UTC hour up to but excluding the next hour. Cross-check datetime and integer-time comparisons. Break down counts for all 40 candidates and all 40 positive controls, including unlisted days.
2. Count the hours with any record in a science mode (`Info` in 1, 2, 3) and with finite radial velocity `V_RTN` and density `N` inside the D3 ranges [125,1000] km/s and [0.01,9500] cm⁻³. Count support in each quarter-hour as well. Report separately how many of the 16 schedules have at least one such candidate. Stop on ambiguous units, frame, records with conflicting duplicate timestamps, or disagreement across time conversions.
3. The [PAS guide](https://swa-pas-data-user-guide.readthedocs.io/en/latest/products.html) discusses a validity flag. The [SPDF master](https://cdaweb.gsfc.nasa.gov/pub/software/cdawlib/0MASTERS/solo_l2_swa-pas-grnd-mom_00000000_v01.cdf) lists `quality_factor`, with no documented equivalence in that dictionary. Do not infer a quality threshold from these values or from agreement with controls. Count availability only. Do not average candidate values, test them against winning thresholds, change any ranking or backfill any speed. Existence, quality and actual retrieval are separate questions. If only a subset has support, report the whole denominator and stop the screen.

## Metadata fixed before reading the samples

| Item | SHA-256 |
| --- | --- |
| Times with matched controls | `d4f99c68f4a0fce129bfc25450c4e1098c338d2e4e09ef8cf3d78ecd1abfcdf6` |
| Directory records | `058685ae0148eee3954963150c70f2270e2f03343d768ab8bea30db246041063` |
| Selected versions | `a39b65ec97375464781a446a6f9124ff3f3796c1aa0ae81285af58a963b62b3d` |
| Master CDF | `1dfe4d804421c59c053d7950ac54b550150f4747db920d33ed59fc3719bb80a1` |
