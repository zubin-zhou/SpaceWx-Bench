# Sources, changes and limits

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

All inputs are historical. The ceiling is 13 December 2026 at 15:09:54 UTC with any earlier parent cutoff retained. The last scheduled outcome here is 30 September 2026. Versions subsequently found at the same URLs can differ. The MIT [license](LICENSE) covers the project software and documentation. Original provider terms apply to the data. Retain notices, cite the providers and report the exact release and assumptions. The providers do not endorse the benchmark or any operational use.

## Measurements and forecasts

* D2 uses loss sums and counts from the [coverage study](../../updates/refresh/sources.md). Credit NASA GSFC SPDF and the [OMNI compilation](https://doi.org/10.48322/1shr-ht18), its instrument teams and contributing observatories, [WDC for Geomagnetism, Kyoto, Geomagnetic Dst index](https://doi.org/10.17593/14515-74000) and INTERMAGNET. Follow the [WDC rules](https://wdc.kugi.kyoto-u.ac.jp/wdc/Sec3.html). Do not redistribute the indices or use them commercially. No raw Dst observations are supplied. The aggregate file retains the parent study's other diagnostic arrays. Its cross-archive subset also credits [MagNet V1](https://doi.org/10.5281/zenodo.8197443), NOAA and the ACE and DSCOVR teams. This analysis uses only annual and time-block totals.
* For Kp, credit GFZ Helmholtz Centre for Geosciences, GFZ Data Services, J. Matzka and colleagues, [Geomagnetic Kp index and derived indices](https://doi.org/10.5880/Kp.0001), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The values are in integer thirds, aligned to three-hour intervals.
* Credit NOAA NWS Space Weather Prediction Center (SWPC), NCEI, GOES instrument teams and [Iowa State University IEM](https://mesonet.agron.iastate.edu/nws/text.php). Numerical bulletin fields, issue clocks, verification and derived event indicators follow the [source guide](../../../docs/UPDATE-SOURCES.md). X1+ daily peaks are a proxy for the stated forecast event.
* Credit the Canadian Solar Radio Monitoring Program, NRC Canada, Natural Resources Canada, DRAO and the Penticton program. For reports and verifying daily observations see [RSGA](https://www.ngdc.noaa.gov/stp/space-weather/swpc-products/daily_reports/reports_solar_geophysical_activity/), [Daily Solar Data](https://www.ngdc.noaa.gov/stp/space-weather/swpc-products/annual_reports/daily_solar_indices_summaries/daily_solar_data/) and the [version notes](../../generalization/radio/sources.md). The same-day report observation and the later verification can differ.
* For the 2012–22 RSGA file identities and the historical reports underlying the numeric derivatives, credit Enrico Camporeale (2025), [Verification of the NOAA Space Weather Prediction Center solar flare forecast (1998–2024)](https://doi.org/10.5281/zenodo.16620803), version 1, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We extracted issue dates, solar radio flux values and exclusions, joined to earlier numeric ledgers, added annual regression forecasts and computed loss contrasts. The source is not a delivery log. The adapter accepts the corresponding 4,735 dated report members. The results use the 3,642 dates covered by the earlier numeric ledger.

## Dated public evidence

* The [Internet Archive Wayback Machine](https://web.archive.org/) and [Arquivo.pt](https://arquivo.pt/) provide public historical indexes. Their metadata covers two SWPC endpoints, sgarf.txt and 3-day-forecast.txt. The [CDX fields](https://github.com/internetarchive/wayback/blob/master/wayback-cdx-server/README.md) identify returned timestamps, URLs, HTTP status and payload digests. Retain successful entries including repeated observations. CDX SHA-1 is a historical content identifier. The seven near-window examples are also checked against directly retrieved archived bytes by SHA-256. We provide the metadata used, links for the dated exemplars and the checks, without redistributing any of the original report prose.
* Credit [NASA CCMC iSWA](https://ccmc.gsfc.nasa.gov/tools/ISWA/) for the [historical NOAA three-day bulletin mirror](https://iswa.gsfc.nasa.gov/iswa_data_tree/index/geomagnetic/Forecast_Kp/NOAA-SWPC-3-day/2024/11/). The six listed months run from October 2024 to March 2025. Use exact byte identities and an additional header-time restriction. An HTTP Last-Modified value cannot certify what set that clock or when a subscriber received a message.
* The original two channels can share one issued product. The independent clocks describe different kinds of evidence. Missing or late observations do not count as failed deliveries. No email, subscriber or user telemetry is involved.

## Contents of the data folder

| Artifact | Contents |
|---|---|
| inputs.zip | Unmodified audit input bundle. See its [column guide](../../ranking/audit/SOURCES.md). Stored forecasts anchor the recent comparison. Older summary files are not read. |
| losses.npz, axes.json, clocks.json | Annual disjoint patterns, time blocks, learner and view names, annual counts and fold dates. See [array definitions](../../updates/refresh/format.md). |
| context.csv, earlier.csv | Historical inventory and derived earlier numerical fields. Date or value failures stay in the ledger. |
| captures.csv, digests.csv, iswa.csv | Capture metadata, raw and reconstructed payload hashes, checked historical mirror dates and identities. |
| sizeproofs.json, duration.json | Prior fixed witnesses and additional candidate weights and missing-file lists. The checker recomputes their attained losses and ceilings. No optimizer is needed for replay. |

All published arrays and hashes are preserved as byte strings under the replay locks. The small release is sufficient to test these comparisons. Full original observation processing and other model training depend on exact historical versions.
