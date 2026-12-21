# Source boundaries and redistribution

The [software licence](LICENSE) covers original code. The data remain subject to the respective sources below. Keep [CREDIT.txt](CREDIT.txt), this file and [solar/SOURCES.md](solar/SOURCES.md) with the archive and downstream copies. Cite the original data when publishing results. The numerical study includes no subscriber, device, delivery, household or individual customer records.

## Electricity

**Contains BMRS data © Elexon Limited copyright and database right 2026.** [Licence for use of BMRS data](https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/). Retain this statement and the link in copies and adaptations and require the same acknowledgement and onward requirement in any further sublicence. Parties to the Balancing and Settlement Code should consult their governing terms. This is an independent historical analysis. Elexon has not endorsed it. Suppressed batches and completed versions are constructed conditions, never reports of provider failures.

We queried Elexon's [BMRS Insights API](https://bmrs.elexon.co.uk/api-documentation/endpoint) for the [national demand forecast day](https://www.elexon.co.uk/bsc/glossary/national-demand-forecast-day/) (NDFD) and the [initial national demand out-turn](https://www.elexon.co.uk/bsc/glossary/initial-national-demand-out-turn/) (INDO). The target is the peak half-hour average in MW, not energy, a 24-hour daily mean or the maximum instant. INDO is the verification series for this study. It is based on initial operational metering. It is not the final settlement truth. [Settlement periods](https://www.elexon.co.uk/bsc/glossary/settlement-period/) refer to UK local time. On days of a clock change we require 46 or 50 periods, as applicable.

The glossary describes production on working days. The queried series returns one timestamp containing 13 forecasts **every day** in 2022–25. We evaluate those numeric records, including weekends and repeats. We do not infer independent new model fits, a transmission format, an unmodified contemporaneous data vintage or actual delivery from the published times. All new inputs and verification periods end well before the inherited global ceiling of 2026-12-13 15:09:54 UTC.

## Solar radio flux

SpaceWx-Bench, scientific use. **SIDC, RWC Belgium, Royal Observatory of Belgium**, [printed products](https://www.sidc.be/spaceweatherservices/managed/services/applications/archive/) and [ROB Virtual Observatory Data Center](https://vo-tap.oma.be/tableinfo/sidc_f107_forecast.epn_core). Belgian data are provided for private, educational and scientific purposes subject to ROB conditions. Commercial use requires prior express permission. Preserve the project name, source URL and attribution on copies or publications. [Source-specific conditions](solar/SOURCES.md) apply, including those for US archives, underlying measurements and the Camporeale [Zenodo data](https://doi.org/10.5281/zenodo.16620803) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The transformations are screening, alignment, forecast construction, fixed-choice comparisons and sensitivity analysis.

The five issued panels and the verification member are byte-for-byte members of the earlier SpaceWx-Bench study. [Frozen software](../../generalization/transfer) and data and source documents. The new numerical kit can run without those downloads. The larger parent kit covers the six original tasks.

## Re-reading historical sources

`inputs.zip` retains the entire numerical content of both BMRS series in the specified windows. We remove the constant dataset field and collapse exact boundary duplicates. The `origins` directory records URL, response size, row count and SHA-256 for each window. The second capture uses different boundaries on the same historical interval. It is a consistency check at retrieval time, not a second provider or future holdout. The earlier 90-day INDO query was rejected by the API. Accepted slices use 27 days or fewer. No unsuccessful slice contributes records. The separate intraday NDF product was excluded at the structural stage.

The optional commands below contact the named provider. Run inside the extracted kit in a writable directory. Network and continued version availability are unnecessary for the offline study. A difference is a discrepancy to investigate. Do not overwrite the archived input or substitute new results.

```sh
python -B get_bmrs.py first
python -B get_bmrs.py second NDFD --days 74
python -B get_bmrs.py second INDO --days 24
python -B normalize.py first
python -B normalize.py second
```

To rebuild `inputs.zip` from a matching primary capture, point `--solar-study` at the extracted original transfer study containing `inputs.zip` and `--solar-issued` at its reproduced `predictions/issued.zip`. The member hashes must match the parent before copying.

```sh
python -B normalize.py first --solar-study TRANSFER --solar-issued ISSUED_ZIP --destination rebuilt
```

No sampling probabilities can be attached to historical gaps. Regional coverage and source changes may affect comparisons. This research does not support grid, navigation or emergency action.
