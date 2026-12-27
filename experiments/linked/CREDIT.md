# Sources and scope

SpaceWx-Bench uses historical records. Retain provider credits, identifiers and terms with the material. The [MIT license](LICENSE) applies to the project's software and documentation. It does not relicense observations or third-party programs. The public tables, numeric weights and aggregate verification fixtures support scientific reproduction. No raw D2 observations, per-case D2 forecasts, personal information or email correspondence are included in this experiment.

## Geomagnetic and wind observations

Credit NASA GSFC Space Physics Data Facility, OMNIWeb, the [OMNI compilation](https://doi.org/10.48322/1shr-ht18), [King and Papitashvili](https://doi.org/10.1029/2004JA010649) and the contributing field and plasma instrument teams. See [OMNI documentation](https://omniweb.gsfc.nasa.gov/html/ow_data.html) and [citation guidance](https://omniweb.gsfc.nasa.gov/html/citing.html). Credit [WDC for Geomagnetism, Kyoto, Dst](https://doi.org/10.17593/14515-74000), the data suppliers, cooperating observatories including Kakioka, Honolulu, San Juan and Hermanus, and INTERMAGNET. Follow the [WDC rules](https://wdc.kugi.kyoto-u.ac.jp/wdc/Sec3.html). Obtain observations from the providers. Credit GFZ, Matzka et al. and the observatories contributing [Kp](https://doi.org/10.5880/Kp.0001).

## Bulletins

Acknowledge NOAA SWPC, NCEI and the Iowa Environmental Mesonet, SIDC / RWC Belgium at the Royal Observatory of Belgium, Natural Resources Canada, NRC Canada and DRAO, GFZ and the data contributors. Retain the source notes, licenses and acknowledgments inside the unmodified Decisions input file. The kit includes the original task manifests, the input schedules and the nested solar study. See the [update notices](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/docs/UPDATE-SOURCES.md) and [source register](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/SOURCES.md).

## Intellectual contribution and intended use

An external reader proposed the header-clock failure examples and uniform bound, highlighted the Dst state explanation and tried different Kp weights. These led to controlled experiments on already inspected dates. We provide the full comparison grid, alternative recovery rules, a bound with cancellation, a lower-order impossibility example, explicit when-to-stop tests and separate raw checks. The proposed 0.2 weight and the motivating dates are exploratory. The examples do not show adoption or independent replication by outside users.

The tools are meant for historical evaluation. Never base an actual warning, launch, grid intervention or other safety-critical decision on these hypothetical arrival times, thresholds or stress outcomes. A test file can be downloaded by a participant. Hashes verify consistency, not genuine pre-outcome publication. Report the distinction between a reconstructed access rule, an archived product timestamp and actual receipt.
