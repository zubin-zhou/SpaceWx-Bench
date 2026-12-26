# Source decisions for the ML download

The [Wind and PSP snapshot](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/docs/SNAPSHOT.md) covers Wind, MFI and SPC under their own terms. It is inside the bundled Starter. Retain the provider credits and keep any additional observations private.


MIT covers project code. Keep this notice with the arrays. No agency endorses the benchmark. All reconstructions are for historical research. Do not describe transformed numbers as official products. The ML download includes D7 arrays, candidate inputs, software, checksums and a complete Starter. The separately verified [starter](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/SOURCES.md) retains its own notices and research fixtures. Local generation does not grant permission to republish.

## Included numerical fields

* D7 bulletin values, time and version keys come from NOAA/NWS Space Weather Prediction Center three-day forecasts, NOAA NCEI and Iowa State University's Iowa Environmental Mesonet. [NWS terms](https://www.weather.gov/disclaimer) allow reuse except where otherwise marked. [IEM terms](https://mesonet.agron.iastate.edu/disclaimer.php) cover the archive. We align the numerical Kp forecasts by lead and encode Kp in thirds. No original messages or logos.
* D7 training and validation labels use [Kp](https://doi.org/10.5880/Kp.0001), GFZ Helmholtz Centre for Geosciences, GFZ Data Services, J. Matzka and colleagues and the contributing observatories. [GFZ terms](https://kp.gfz.de/en/about-kp), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include UTC alignment, partitioning and thresholding at Kp >= 5. Retain attribution and mark further changes.
* Native probabilities are project model outputs using retrospective OMNI. Credit NASA SPDF, the OMNI team, WDC for Geomagnetism Kyoto and contributing observatories. No OMNI observations or Dst values in these arrays. Use for research. No commercial clearance for downstream use of Kyoto-dependent products is asserted.

## Excluded from this ML archive

[inputs.csv](inputs.csv) maps 251 scalar and 108 proxy entries to the policies below. Overlapping files are listed in both roles. Hashes identify registered versions, not rights. All local observation caches, derived folds and proxy studies stay private by default.

| Key or task | Provider and decision |
|---|---|
| Wind | NASA COHOWeb Wind merged series, MFI and SWE teams. Retrieve from SPDF. |
| MFI | Wind magnetic field, Wind MFI and CDAWeb. Retrieve from NASA. |
| SPC | Parker Solar Probe SWEAP/SPC via COHOWeb. Retrieve with mission credit. |
| PAS | Solar Orbiter SWA/PAS via COHOWeb. Preserve ESA and team terms. No independent redistribution assumed. |
| Horizons | Two [JPL vector tables](https://ssd-api.jpl.nasa.gov/doc/horizons.html) already in the starter. No new mirror. |
| OMNI2 | [OMNI](https://omniweb.gsfc.nasa.gov/html/citing.html) includes Kyoto Dst. Obtain directly for research only. |
| Proxy Dst | The proxy uses the same registered OMNI2 Dst column. Keep measurements local under the source terms. |
| swpc_rtsw_mag_P1M | NOAA SWPC real-time magnetic field via ISWA. Retrieve locally, no blanket rights inferred from hosting. |
| swpc_rtsw_plasma_P1M | NOAA SWPC real-time plasma via ISWA. Same treatment. |
| D4 | SWPC forecast fields and GFZ Kp under the notices above. Export locally. |
| D5 | SWPC R3 forecasts and NOAA NCEI GOES-R science flare reports. Export locally without relicensing the catalog. |
| D6 | SWPC forecasts, NOAA NCEI and Canadian F10.7 from NRC Canada, DRAO Penticton and Natural Resources Canada. No unrestricted Canadian redistribution assumed. Preserve [source-specific credits](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/experiments/generalization/radio/sources.md), including earlier Camporeale material where used. |

[SPDF policy](https://spdf.gsfc.nasa.gov/data_use_policy.html) has a CC0 default with exceptions for third-party terms. [Kyoto rules](https://wdc.kugi.kyoto-u.ac.jp/wdc/Sec3.html) require scientific use, acknowledgement and no commercial use of the indices. Cite [Dst](https://doi.org/10.17593/14515-74000) and the relevant observatories. Do not mirror mixed files under CC0. For another use or uncertain rights, check with providers before distribution. See [additional product credits](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/docs/UPDATE-SOURCES.md).
