# Rebuild the optional historical studies

The seven forecast tasks and the R1–R3 service comparisons do not require these extra downloads. Use a current checkout for the main benchmark. The optional studies below need additional records. The public packages keep selection rules, file identifiers, checksums and research outputs. Source records and feature arrays for these checks must be generated locally. Do not redistribute the resulting cache.

## Supplementary images

* [Checks](kits/SpaceWx-Bench-Checks.zip) uses 1,984 separately selected NOAA SUVI 195 Å frames. Follow its README to retrieve NOAA objects, Surya and SDOFMv2 and to compute the three image blocks locally. The default CPU checks exclude the two encoder outputs.
* [Images](kits/SpaceWx-Bench-Images.zip) scores saved LASCO C2 forecasts. To refit, run `python c2/check_frames.py frames --fetch` then `python run.py --out full-c2 --frames frames`. This retrieves 2,502 SOHO files for 1,251 accepted pairs. The core three-band SUVI inputs remain separate.
* For HMI and AIA follow the SDO instructions below. Each source retains its own terms.

## Restore the historical checkout

Use a complete clone of this repository, CPython 3.11 and fresh private directories outside the clone. Allow several GB for the restored checkout. From the repository root:

~~~sh
python -m pip install requests beautifulsoup4
python provider_inputs.py ../provider-cache ../private-replay --download
cd ../private-replay
python replay.py
~~~

Use the restored checkout for any command that reads the Belgian, US cross-archive, early DAYTDF or British records, including Alerts, Deadlines, Fractions, Value, full Records, Transfer, Horizons, Lead Audit and associated decision studies. Follow the original instructions there. Do not upload that checkout or the cache. A subsequent run can omit --download and use the same cache with a new output directory. Interrupted source downloads can resume. If an upstream edition has changed, the program stops. Obtain the registered edition from the provider rather than substituting another date or changing a checksum.

* **Extended US radio records.** The [Transfer inventory](experiments/generalization/transfer/archives.json) lists the NOAA daily solar data, IEM DAYPRE and the Camporeale collection on Zenodo. The loader reuses the core Action package locally and checks the registered versions. The optional 1996 onward cross-archive calendar is separate from the D6 split. See [attribution](experiments/generalization/transfer/SOURCES.md).
* **Earlier Kp and flare bulletins.** The [2013–2022 protocol](experiments/generalization/decade/curation.md) uses IEM DAYTDF, NOAA GOES event lists and GFZ definitive Kp. The loader normalizes IEM duplicate filename suffixes only after matching each message digest and multiplicity. It runs the existing parsing scripts and checks six table hashes. This can require thousands of requests. Run only for historical study reconstruction. The core D4 and D5 tasks do not require them.
* **Belgium.** [ROB/SIDC archive](https://www.sidc.be/spaceweatherservices/managed/services/applications/archive/) product meu, June 2001 through September 2026, and [ROB TAP](https://vo-tap.oma.be/tableinfo/sidc_f107_forecast.epn_core). The public witness retains row identifiers, timing, order and hashes. The script reconstructs forecast values from your TAP query and printed bulletins, re-parses the bulletins and reissues the forecasts. See [source conditions](experiments/records/RIGHTS.md) and the [table audit](experiments/generalization/transfer/TABLE.md). Credit SIDC, RWC Belgium, Royal Observatory of Belgium and retain the source URL. Commercial use requires prior written permission.
* **Great Britain.** [Elexon BMRS](https://data.elexon.co.uk/bmrs/api/v1) datasets NDFD and INDO. Exact publication intervals, URLs and SHA-256 values are in [origins](experiments/records/origins/). Contains BMRS data © Elexon Limited copyright and database right 2026. Retain this notice and require the same on further distribution under the [BMRS terms](https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/). No endorsement.

The check covers five regenerated tables, each nested archive and the complete private file manifest. It does not depend on a prior Git commit or a mirror of the omitted tables.

## Other sources

Use the [core file register](docs/snapshot.csv) for OMNI2, Solar Orbiter and NOAA solar wind via ISWA. OMNI2 stays at source. For the last year use the registered January–September prefix, and for ISWA verify the uncompressed response. Follow the [snapshot instructions](docs/SNAPSHOT.md). Core input bundles remain distinct from the optional study downloads.

For SDO use the [AIA protocol](docs/AIA.md) and [physics instructions](docs/REPLAY-MAP.md). Obtain FITS images at source. The AIA kit provides a download manifest and code to generate image features locally. For other historical checks follow the [source register](SOURCES.md). DONKI is not required by V15. Historical CME score rows are research outputs and are outside the paper results. Original provider terms apply separately from the software license.
