# Rebuild the optional historical studies

The seven forecast tasks and the R1–R3 service comparisons do not require these extra downloads. Use a current checkout for the main benchmark. The supplementary Belgian bulletin, British electricity and cross-archive studies use provider downloads. The public study kits contain hash receipts in place of the Belgian and British input tables. A receipt is not a model input.

## Restore the historical checkout

Use a complete clone of this repository, CPython 3.11 and fresh private directories outside the clone. Allow several GB for the restored checkout. From the repository root:

~~~sh
python -m pip install requests beautifulsoup4
python provider_inputs.py ../provider-cache ../private-replay --download
cd ../private-replay
python replay.py
~~~

Use the restored checkout for any command that reads the Belgian or British records, including full Records, Transfer, Horizons, Lead Audit and associated decision studies. Follow the original instructions there. Do not upload that checkout or the cache. A subsequent run can omit --download and use the same cache with a new output directory. Interrupted source downloads can resume. If an upstream edition has changed, the program stops. Obtain the registered edition from the provider rather than substituting another date or changing a checksum.

* **Belgium.** [ROB/SIDC archive](https://www.sidc.be/spaceweatherservices/managed/services/applications/archive/) product meu, June 2001 through September 2026, and [ROB TAP](https://vo-tap.oma.be/tableinfo/sidc_f107_forecast.epn_core). The script uses the original query and vintage witness, re-parses the bulletins and reissues the forecasts. See [source conditions](experiments/records/RIGHTS.md) and the [table audit](experiments/generalization/transfer/TABLE.md). Credit SIDC, RWC Belgium, Royal Observatory of Belgium and retain the source URL. Commercial use requires prior written permission.
* **Great Britain.** [Elexon BMRS](https://data.elexon.co.uk/bmrs/api/v1) datasets NDFD and INDO. Exact publication intervals, URLs and SHA-256 values are in [origins](experiments/records/origins/). Contains BMRS data © Elexon Limited copyright and database right 2026. Retain this notice and require the same on further distribution under the [BMRS terms](https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/). No endorsement.

The check covers five regenerated tables, each nested archive and the complete private file manifest. It does not depend on a prior Git commit or a mirror of the omitted tables.

## Other sources

Use the [core file register](docs/snapshot.csv) for OMNI2, Solar Orbiter and NOAA solar wind via ISWA. OMNI2 stays at source. For the last year use the registered January–September prefix, and for ISWA verify the uncompressed response. Follow the [snapshot instructions](docs/SNAPSHOT.md). Core input bundles remain distinct from the optional study downloads.

For SDO use the [AIA protocol](docs/AIA.md) and [physics instructions](docs/REPLAY-MAP.md). Obtain FITS images at source. The AIA kit provides a download manifest and code to generate image features locally. For other historical checks follow the [source register](SOURCES.md). DONKI is not required by V15. Historical CME score rows are research outputs and are outside the paper results. Original provider terms apply separately from the software license.
