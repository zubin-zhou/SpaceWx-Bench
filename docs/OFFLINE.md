# Offline D3 and R1 refits

Extract the entire folder to a short path. Use a fresh Python 3.11 environment.

    python -m pip install -r requirements.txt
    python run.py

After installation neither task needs a network. Use --task D3 or --task R1 to select one and --out NEW_FOLDER for another run. D3 should score 101.140010 km/s in results/D3/run/primary.csv. For the R1 control compare results/R1/policy.csv with the frozen r1_no_dst table. Bulletin covers 29 storms at 1,077 false hours and History 26 at 777. The extracted results/starter also supports the other original workflows. D2 and the primary R1 proxy still require original inputs for raw reconstruction.

## Sources and scope

* Six 2020–2025 NASA SPDF COHOWeb hourly files, unchanged, with receipts. Credit Solar Orbiter, ESA/NASA, the SWA/PAS team, NASA SPDF and HelioWeb. Product: https://omniweb.gsfc.nasa.gov/coho/form/solo.html . SPDF default CC0 and exceptions: https://hdrl.gsfc.nasa.gov/data_use_policy.html . Mission credit: https://cdaweb.gsfc.nasa.gov/pub/data/solar-orbiter/00readme.html . This release concerns the SPDF merged product only.
* wind.npz train: hourly from 2011-01-01 UTC through 2024, OMNI2 columns 24,23,16,8 and 38 (zero based), speed, density, Bz, field strength and Kp in tenths. Four physical fields have missing sentinels replaced by NaN. No Dst column. Credit NASA SPDF OMNI and data providers https://spase-metadata.org/NASA/NumericalData/OMNI/PT1H and J. Matzka et al., GFZ Kp https://doi.org/10.5880/Kp.0001 (CC BY 4.0 https://creativecommons.org/licenses/by/4.0/).
* wind.npz wind: our hourly quality-filtered aggregates of NOAA/NWS SWPC RTSW magnetic and plasma observations via NASA CCMC ISWA (ACE, DSCOVR, SOLAR1), same four physical fields, Dec 2022 through Sep 2026 UTC. Unofficial research processing, no endorsement. NWS public information is not subject to US copyright. https://www.swpc.noaa.gov/products/real-time-solar-wind and https://www.weather.gov/disclaimer . This Offline ZIP contains hourly aggregates. [Inputs](INPUTS.md) separately preserves the minute series. Archived values cannot establish live availability.
* For raw regeneration use the bundled Starter analysis/r1_no_dst.py with the provider files listed in analysis/history/data/input_manifest.csv. The arrays correspond to wind and data immediately after np.vstack(parts). Compare the four result CSVs. The original edition, attributions and third-party terms in Starter/SOURCES.md still apply. The code license does not relicense provider material.

ZIP SHA-256: `2af1c3f34f68cb99b6100f155043a5d597b7119f97fbc1f902815ceb956dd3bb`
