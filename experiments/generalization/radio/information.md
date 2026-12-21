# Additional observation in the later bulletin

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This is a **post-score sensitivity**, specified after seeing the first full D6 tables (scores.json SHA-256 `27addc6d51359c83876ab62626e0211e689ed4b8e80cd877f64bc0a9822ff4a1`). On the 2023–25 matched 24-to-21 h dates the DAYIND baseline never advances to another observation date. A report may include a more recent observation as well as a prediction. We inspected issue-hour frequencies and whether the observed field is positive in section IV of RSGA. We have not calculated its errors for this test.

## Scope and clocks

Use only the already locked NCEI RSGA copies. No use of earlier RSGA material without HTTP evidence. Target years 2023–25 and the January–September 2026 extension. Use the same six decision times and DSD verification as before. Include every date in each period and show individual years. Leave the main experiment, learning inputs and previous comparisons unchanged.

Check the observed date against the file date and the first predicted date against the following day. Keep unresolved dates and nonpositive or unavailable numbers in the inventory but withhold those measurements. Require the printed issue (at the beginning of the indicated minute) and the HTTP modification evidence to be no earlier than the nominal 20 UTC observation. Use the upper end of the printed minute and the exact HTTP timestamp for availability. Exclude any observation whose date reaches the target date, even if a report is misdated. Apply no later corrections to historical views.

## Fixed contrasts

1. Start from the original DAYIND persistence rule. Update it only with a strictly newer dated valid RSGA observation, at most seven calendar days old at the decision, including the decision day itself when released. Never extract a measurement from the verification file. Keep DAYIND on date ties. Show the number of changes in date and value, and the number of same-day observations. Report both MAE and RMSE on all dates.
2. Compare the original combined service, the RSGA forecast with the updated observation as backup, the direct forecasts and the half blend of the combined service with the updated observation to the updated persistence rule. Also compare the combined service and the updated observation to the original persistence. For the selected RSGA report when it has a valid measurement, compare the prediction and the observation **within the same copy** on the same date. This pairs what a recipient could read together. It may use an older observation than the updated rule. Retain limited coverage. A forecast service and an observation may share sources.
3. Compare 48 to 24 h, 72 to 48 h and all three +3 h decisions with both observation rules. Calculate each change in forecast loss minus the corresponding change in persistence loss and report at both endpoints. Repeat the 48-to-24 and 24-to-21 h matched DAYPRE comparison and allocation with the updated level. Include all cases and distinct observation dates. As before this is loss accounting with no claim to identify internal information use.
4. Test fixed lags of 15, 60 and 180 minutes on the RSGA measurement release alone in addition to no lag. Compare the same frozen combined predictions against this delayed baseline. This perturbs access to an **extra** observation feed. Do not use delayed RSGA measurements alongside forecasts from a supposedly unavailable copy in the same-copy contrast. No timing assumption recovers actual arrival.

For MAE contrasts apply the same paired calendar blocks and stability checks specified in [accounting.md](accounting.md). A delayed decision does not meet the earlier deadline. Do not reward the forecast for access to a more recent measurement without also reporting the comparison using that measurement.
