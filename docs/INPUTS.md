# SpaceWx-Bench forecast inputs

This unofficial research snapshot contains 92 monthly NOAA/SWPC one-minute real-time solar wind files and six Solar Orbiter hourly files. No OMNI2 or Kyoto Dst observations are included. The snapshot preserves historical records and does not establish when each value was available operationally.

[Download SpaceWx-Inputs.zip](../kits/SpaceWx-Inputs.zip) (58.8 MB). SHA-256 `48c0b75ddad7fd49bba374391c746cee73b0fdd245638ebceb97908a2a9b48d0`.

Keep SpaceWx-Inputs.zip beside Quickstart start.py and run `python start.py --check-inputs` to verify and fetch remaining inputs or `python start.py --all` to build the arrays. Both commands can download this archive automatically. Read the terms for [OMNI2 and Kyoto Dst](https://wdc.kugi.kyoto-u.ac.jp/wdc/Sec3.html) first. For a manual Starter cache, copy the D3 and proxy folders into a new private cache. Do not replace existing files without verifying their edition.

## NOAA/SWPC solar wind

The proxy folder contains the original numerical CSV series compressed with gzip, one monthly query per feed from December 2022 through September 2026 UTC. m denotes the magnetic field and p the plasma measurements. The CSV bytes after decompression match the Frozen manifest. See swpc.csv for query URLs, uncompressed SHA-256, sizes and row counts. SHA256SUMS checks the packaged files, including compressed inputs.

Credit [NOAA/NWS Space Weather Prediction Center](https://www.swpc.noaa.gov/products/real-time-solar-wind), ACE, DSCOVR and SOLAR-1, and NASA Goddard's Community Coordinated Modeling Center (CCMC) for access via [ISWA HAPI](https://ccmc.gsfc.nasa.gov/tools/ISWA/). See [magnetic field metadata](https://iswa.gsfc.nasa.gov/IswaSystemWebApp/hapi/info?id=swpc_rtsw_mag_P1M) and [plasma metadata](https://iswa.gsfc.nasa.gov/IswaSystemWebApp/hapi/info?id=swpc_rtsw_plasma_P1M).

Under the [NWS notice](https://www.weather.gov/disclaimer), public-domain NWS information is not subject to US copyright. Preserve attribution and any third-party terms. Do not claim authorship of government data, imply endorsement, or present modified data as official. This archive is independently assembled. No agency endorsement or separate ISWA redistribution license is claimed. Please acknowledge CCMC and report publications as requested in its [publication policy](https://ccmc.gsfc.nasa.gov/publication-policy/).

## Solar Orbiter

The D3 folder contains the same six 2020-2025 COHOWeb hourly products and receipts as SpaceWx-Offline.zip. Credit Solar Orbiter, ESA/NASA, the SWA/PAS and MAG teams, NASA SPDF and HelioWeb. The [ESA SWA record](https://esdcdoi.esac.esa.int/doi/html/data/heliophysics/SolarOrbiter/SWA.html) lists DOI 10.5270/esa-ahypgn6 and [CC BY-NC 3.0 IGO](https://creativecommons.org/licenses/by-nc/3.0/igo/). This notice concerns the SWA source and does not establish a single license for the merged files. Keep the credits and limit reuse to noncommercial research unless further rights are confirmed. [Product](https://omniweb.gsfc.nasa.gov/coho/form/solo.html) / [SPDF policy and exceptions](https://hdrl.gsfc.nasa.gov/data_use_policy.html). See the receipts for source details. Provider terms apply separately from the MIT code license.
