# Prespecified analyses on the fixed Wind and spacecraft calendars

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Historical archive cutoff 2026-12-12 15:28:13 UTC. Freeze these rules before computing the new independent-model contrasts. No new observations. The original calendar results and internal post-hoc fallback checks on Wind, Dst and both spacecraft are known. The D3 endpoints and interpolated fallback family are a reproducibility and sensitivity analysis of that discovery. Prior inspection prevents a confirmatory interpretation on these dates. Do not tune rules on this panel. The companion D2 and external checks have separate protocols.

## Eligibility and weighting

Use the unchanged calendar replay, archive versions, templates, lead times, training membership, measurement and availability masks. D1 has 692 scheduled slots, D3 has 522 Solar Orbiter and 818 PSP. Restrict to the physical domain first. Reuse the complete-window training folds, D1 alpha 1 standardized Ridge fits and D3 source-trained AR without changing training or preprocessing. Generate forecast files without using verification labels. Unverified targets remain unknown. Weight D1 equally by measured issue and D3 equally by represented orbit then measured date. For common-only RMSE normalize afresh on common measured dates, but retain the original measured-calendar weights when decomposing policy loss. Count contributing groups.

## Controlled experiments

* Wind A is the filled 96-feature Ridge. B is the same strict Ridge. Common fallbacks are the existing last allowed field (fold mean if unavailable), the 24-lag field-only Ridge on complete field windows with the preceding fallback otherwise, and the fold training target mean. Reproduce both published contrasts.
* Spacecraft A uses source AR if the last speed exists. B applies the original history rule to the very same AR. The first fallback is 400 km/s. The second uses the last permitted speed at t−2 h, otherwise 400. Use each fallback symmetrically. The original constant and the review counterexample are known. Also evaluate the entire prespecified interpolation from constant to last speed on available rows. Do not pick an optimal coefficient.
* For the D3 interpolation, sum differences in squared errors with one common verifying speed per target. Under the same [125,1000] km/s assumption use equal scheduled orbit weights for full-calendar bounds. Algebraically solve for transitions in the measured MSE difference and each conditional bound using the roots of the piecewise polynomials. Check the two endpoints with a direct computation. Do not infer across missions or interpret the crossing points as deployable coefficients. D1 lacks a defensible finite range, so no missing-truth certification there.

## Different methods on identical opportunities

* D1 A is strict multichannel Ridge and B is the field-only Ridge issuing whenever all 24 field lags are present, regardless of other inputs. The model and its full-calendar batch predictions are already available. Apply this input-only rule afresh to the public feature file and frozen field readout. Verify equivalence to the existing strong fallback on the relevant keys. Persistence then training mean is the primary common fallback. Sensitivity uses the training target mean. No new tuning.
* D3 A is strict source AR and B is a trailing median of the 12 latest permissible hourly speed bins (t−2 through t−13), issued when at least 9 are valid, without a mandatory latest value. Fixed rule to allow non-nested input requirements. Compare both with the same two fallbacks as above. The median is an untrained local control. Do not infer the effect of spacecraft transfer from a comparison with a local control.
* Report method issuance, direct measured overlap, common and policy RMSE and signed differences A minus B. Report each of the four availability cells (both, A only, B only, neither), counts and weighted contributions to the calendar MSE gap. Check that contributions sum to the full measured difference. Identical fallback implies zero loss difference on neither. No requirement of rank changes.

## Uncertainty and checks

Use the original percentile intervals and paired draw identities. D1 uses 2,000 year-stratified 27-day fixed calendar block draws, seed 314159. D3 uses 10,000 whole-orbit draws, seed 20261212. D2 companion uses 4,000 circular moving 28-day blocks within year, seed 314159. Keep masks on draws. Withhold intervals with fewer than two contributing groups or less than 95% valid draws. Compare alternate minus primary policy differences on the same draws. Report leave-one-orbit-out ranges. Distinguish measured sampling intervals from full-calendar bounds. Arithmetic checks, external submission checks and prior manuscript reproduction are mandatory. Any outside analysis is exploratory.
