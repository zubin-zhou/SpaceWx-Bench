# SpaceWx-Bench forecast inputs

This unofficial research snapshot contains a source register for 92 monthly SWPC responses and six Solar Orbiter hourly files. No OMNI2 or Kyoto Dst observations are included. The snapshot preserves historical records and does not establish when each value was available operationally.

[Download SpaceWx-Inputs.zip](../kits/SpaceWx-Inputs.zip) (1.53 MB). SHA-256 `5b6e0388b48fb66f3e71d14e943642c3a07f19e094ed1470f354af6d18c03451`.

Keep SpaceWx-Inputs.zip beside Quickstart start.py and run `python start.py --check-inputs` to verify and fetch remaining inputs or `python start.py --all` to build the arrays. Both commands can download this archive automatically. Read the terms for [OMNI2 and Kyoto Dst](https://wdc.kugi.kyoto-u.ac.jp/wdc/Sec3.html) first. For a manual Starter cache, copy the D3 folder into a new private cache. Do not replace existing files without verifying their edition.

## NOAA/SWPC solar wind

Quickstart retrieves the CSV series directly from NASA and saves private gzip files, one monthly query per feed from December 2022 through September 2026 UTC. m denotes the magnetic field and p the plasma measurements. The CSV bytes after decompression match the Frozen manifest. See swpc.csv for query URLs, uncompressed SHA-256, sizes and row counts. SHA256SUMS checks the packaged files, including the register.

Credit [NOAA/NWS Space Weather Prediction Center](https://www.swpc.noaa.gov/products/real-time-solar-wind), ACE, DSCOVR and SOLAR-1, and NASA Goddard's Community Coordinated Modeling Center (CCMC) for access via [ISWA HAPI](https://ccmc.gsfc.nasa.gov/tools/ISWA/). See [magnetic field metadata](https://iswa.gsfc.nasa.gov/IswaSystemWebApp/hapi/info?id=swpc_rtsw_mag_P1M) and [plasma metadata](https://iswa.gsfc.nasa.gov/IswaSystemWebApp/hapi/info?id=swpc_rtsw_plasma_P1M).

Under the [NWS notice](https://www.weather.gov/disclaimer), public-domain NWS information is not subject to US copyright. Preserve attribution and any third-party terms. Do not claim authorship of government data, imply endorsement, or present modified data as official. This archive is independently assembled. No agency endorsement or separate ISWA redistribution license is claimed. Please acknowledge CCMC and report publications as requested in its [publication policy](https://ccmc.gsfc.nasa.gov/publication-policy/).

## Data credits

NASA GSFC's Space Physics Data Facility (SPDF) provides the hourly [COHO compilation](https://doi.org/10.48322/6ffx-3441) through COHOWeb. The six 2020–2025 Solar Orbiter files are unchanged SPDF products. Credit the Solar Orbiter mission and instrument teams, ESA, NASA, C. Owen (SWA/PAS) and T. Horbury (MAG), and HelioWeb for trajectory data. Instrument identifiers are SWA 10.5270/esa-ahypgn6 and MAG 10.5270/esa-ux7y320. The [product description](https://spdf.gsfc.nasa.gov/pub/data/solar-orbiter/coho1hr_magplasma/ascii/aareadme_solo) identifies the two Level 2 inputs.

These files are shared for noncommercial research. Preserve the credits and source notices. The [ESA archive terms](https://www.cosmos.esa.int/web/esdc/terms-and-conditions) specify [CC BY-NC 3.0 IGO](https://creativecommons.org/licenses/by-nc/3.0/igo/) for ESA archive data and require prior authorization for commercial use. The code license does not apply to the observations. See the [citation register](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/SOURCES.md) for access dates and other sources.
