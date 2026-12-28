# Does a forecast update survive a change of archive?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

SpaceWx-Bench · D6 · Cross-era, cross-center and product checks

A solar bulletin supplies one reading and three forecasts. A service wants to replace the reading with a forecast when their recent changes agree. Would that reduce error if some reports arrived too late? We change one fact about the evaluation at a time.

* Preserve or discard which forecasts came in the same file. All five pooled periods contain a range of hypothetical miss counts where only the linked losses establish an improvement. No single late fraction shows that discrepancy in more than two periods. Of 48 complete decision years, 30 show a discrepancy.
* Keep the time fixed and change the products. The shift in estimated improvement is concentrated on four dates. Even the best choice of eligible versions of two alternate messages cannot reproduce the original pooled gain. On common dates after a low-value exclusion the sign of the shift is unresolved.
* Inspect a real historical query. Two downloads of the same Belgian forecast table produced different triples for one date. Neither matches a group printed in the corresponding bulletin. [Check the example](TABLE.md).

These are fixed historical stress tests. The clocks differ across centers, target dates overlap, and the archives do not establish subscriber receipt. No training is required for this study. The original fitted US comparisons use their own protocol.

## Start in a fresh directory

Follow the [provider guide](../../../PROVIDERS.md#retrieve-a-single-study) for transfer and extract the restored SpaceWx-Bench-Transfer.zip. Work in the resulting `transfer` directory. A code-only checkout also works after copying both ZIPs from the scientific inputs next to `run.py`. Preserve line endings. See the study release for fixed versions. All output paths must be new.

**First check** with CPython 3.11 and no dependencies or network. This issues the rules, evaluates every whole-file budget and verifies four output identities. The printed numbers are the first counts that can erase a gain, so a larger count means greater tolerance.

```sh
python -IBS quick.py quick-out
```

For Belgium in 2013–September 2026 the first counts are **292 with file links, 250 by month and 289 by month plus the exact reading**. In the offline viewer, save and open `Explore.html` locally. Try 250 late reports and then 5%. The viewer can also be generated locally.

**Full replay** on Windows or Linux x86-64. Use a fresh CPython 3.11 virtual environment, activate it and run the following. The first command needs wheel access or an existing wheel cache. Numerical replay needs no network. For offline installation add `--no-index --find-links PATH_TO_WHEELS`.

```sh
python -m pip install --only-binary=:all: --require-hashes -r requirements.txt
python -IB run.py replay
```

`run.py` reissues predictions, checks their hashes, scores them, builds `Explore.html`, repeats the statistical checks and runs independent calculation and integration tests. It requires all 153 expected identities, including uncompressed members of generated ZIPs, to match [expected.json](expected.json). `machine.json` records the installation separately. No path, clock, network response or supplied score can choose an outcome.

**Your own model** can be run in a separate process using [the CSV guide](ADAPTER.md). The [results and limits](RESULTS.md) include the weak and negative cases. [Methods and file map](METHODS.md) explain every panel and denominator.

### Zenodo access for the 1996–2012 NOAA reports

The [Camporeale record](https://doi.org/10.5281/zenodo.16620803) is public. The [API](https://zenodo.org/api/records/16620803/files/data.zip/content) and [download button](https://zenodo.org/records/16620803/files/data.zip?download=1) serve the same data.zip. No login is needed.

In a current main checkout, provider_inputs.py with --study transfer --download uses experiments/generalization/transfer/retrieve.py. The default request for this file uses five byte ranges (about 9.1 MB). On a timeout or HTTP 502, 503 or 504, the script retries the same range at the other endpoint before trying smaller ranges. Both endpoints use Zenodo, so a service outage can affect both. The same switch applies to the optional --whole-zenodo request. If both endpoints fail, rerun with the same cache. Keep the registered checksums unchanged. A failed integrity check stops recovery.

## Optional reconstruction from providers

This step tests archive recoverability. It is separate from the offline numerical replay. Use [the data terms](SOURCES.md) and a new local directory, without signing in. The original download environment used requests 2.32.3 and beautifulsoup4 4.14.2. Use a separate environment with compatible versions. Leave certificate verification enabled.

```sh
python -IB retrieve.py raw
python -IBS rebuild.py raw recovered
```

If the table differs, stop and preserve the failure. Only the [bounded table recovery](TABLE.md) can reproduce the original, under explicit hash equality. A full-object verification of the Zenodo ZIP is optional. In a fresh directory the following commands also check five additional NOAA copies. Network requests are restricted to historical sources. Run them only when a new audit is needed.

```sh
python -IB retrieve.py raw2 --whole-zenodo --restore-tap
python -IB rebuild.py raw2 recovered2 --corroborate extra --download-extras
```

These paths fail on changes outside the permitted archive identities. Keep the supplied scientific-use input package if a provider is offline. Never substitute a newly published table for an older one.

## Access and credit

[SIDC, RWC Belgium, Royal Observatory of Belgium](https://www.sidc.be/spaceweatherservices/managed/services/applications/archive/) and the [ROB forecast table](https://vo-tap.oma.be/tableinfo/sidc_f107_forecast.epn_core), NOAA SWPC, NOAA NCEI, [Camporeale's archive](https://doi.org/10.5281/zenodo.16620803) and the Iowa Environmental Mesonet. [Source conditions](SOURCES.md) apply to the numerical material. This package supports scientific use. The [MIT license](LICENSE) applies to our software.
