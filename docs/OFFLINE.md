# D3 and R1 refits

Use Python 3.11 in a fresh environment. Read the provider terms below before downloading.

    python -m pip install -r requirements.txt
    python run.py --task D3 --out transfer
    python run.py --task R1 --cache ../private-proxy --out control

D3 runs offline after installation. R1 downloads 92 monthly SWPC files from NASA CCMC/ISWA and 14 annual OMNI2 files (2011–2024) from NASA SPDF. The OMNI2 files include Kyoto Dst. Respect WDC Kyoto's noncommercial terms even though the model excludes Dst. Keep the cache and generated arrays private. The script checks each uncompressed response against the Starter manifest, filters one-minute values, requires 30 valid samples per hourly field and checks both reconstructed arrays before fitting. If a download fails, reuse the cache with a new output path. A changed edition requires the authorized original.

Use --offline to require an existing cache. Quickstart users can point --cache at observations/proxy. For both tasks run python run.py with no task selection. For preparation alone run python prepare_wind.py --cache ../private-proxy --out wind.npz. The full R1 Proxy replay requires two more OMNI2 files. See https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/docs/ACCESS.md .

Check D3/run/primary.csv for 101.140010 km/s and R1/policy.csv for 29 versus 26 storms and 1,077 versus 777 false hours (Bulletin versus History).

## Sources and scope

* Six 2020–2025 NASA SPDF COHOWeb hourly files, unchanged, with receipts. Credit Solar Orbiter, ESA/NASA, the SWA/PAS team, NASA SPDF and HelioWeb. Product: https://omniweb.gsfc.nasa.gov/coho/form/solo.html . SPDF default CC0 and exceptions: https://hdrl.gsfc.nasa.gov/data_use_policy.html . Mission credit: https://cdaweb.gsfc.nasa.gov/pub/data/solar-orbiter/00readme.html . This release concerns the SPDF merged product only.
* wind.npz train: hourly from 2011-01-01 UTC through 2024, OMNI2 columns 24,23,16,8 and 38 (zero based), speed, density, Bz, field strength and Kp in tenths. Four physical fields have missing sentinels replaced by NaN. No Dst column. Credit NASA SPDF OMNI and data providers https://spase-metadata.org/NASA/NumericalData/OMNI/PT1H and J. Matzka et al., GFZ Kp https://doi.org/10.5880/Kp.0001 (CC BY 4.0 https://creativecommons.org/licenses/by/4.0/).
* wind.npz wind: our hourly quality-filtered aggregates of NOAA/NWS SWPC RTSW magnetic and plasma observations via NASA CCMC ISWA (ACE, DSCOVR, SOLAR1), same four physical fields, Dec 2022 through Sep 2026 UTC. Unofficial research processing, no endorsement. NWS public information is not subject to US copyright. https://www.swpc.noaa.gov/products/real-time-solar-wind and https://www.weather.gov/disclaimer . Both the minute data and aggregates stay local. Archived values cannot establish live availability.
* For raw regeneration use the bundled Starter analysis/r1_no_dst.py with the provider files listed in analysis/history/data/input_manifest.csv. The arrays correspond to wind and data immediately after np.vstack(parts). Compare the four result CSVs. The original edition, attributions and third-party terms in Starter/SOURCES.md still apply. The code license does not relicense provider material.


ZIP SHA-256: `9530e726184b3f2638268b94eda020c805954d5a7803e11f39e37d03e37e277d`
