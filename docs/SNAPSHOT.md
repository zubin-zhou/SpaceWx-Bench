# Frozen Wind and Parker Solar Probe inputs

[SPDF data citations and instrument credits](https://github.com/zubin-zhou/SpaceWx-Bench/blob/main/SOURCES.md#spdf-data-citations)

## Build all seven tasks

From a full checkout in a fresh Python 3.12 environment, read the source terms below and install dependencies once. The second command prepares the cache, builds the training arrays and checks a model, CSV and proxy replay.

~~~sh
python -m pip install -r ml/requirements-scalar.txt
python snapshot.py --cache ../observations --all --prepare ../training
~~~

Find train, validation and test arrays in ../training/arrays/D1 through D7. Test labels are withheld. Use a new output directory for each build. To run offline with the complete cache and bundled starter, omit --all. Never upload the cache or generated training folder. For a smaller example, see the [D7 tutorial](../examples/ml/README.md).

## Prepare the inputs

Use Python 3.11 or 3.12 from the benchmark root. To prepare all external observations and the historical proxy after reviewing the provider terms, run:

~~~sh
python snapshot.py --cache ../observations --all
~~~

This downloads missing files. Repeat the command to resume. The script verifies the cache first, then uses a local ZIP, a configured Zenodo version, the pinned GitHub copy and finally original providers. Until a version DOI is configured the Zenodo step is skipped. A mirror must match the pinned ZIP SHA-256. Conflicting local data stop installation. Keep existing results and use a fresh directory for a different edition. The command prepares inputs only. It does not train a model or authorize redistribution.

* Offline Wind only: python snapshot.py --cache ../observations
* Local download from Zenodo: add --archive PATH to point to the downloaded ZIP.
* Verify all without network: python snapshot.py --cache ../observations --check-all --proxy
* For D1-D3 only use --download --fetch instead of --all.
* With a version DOI add --doi 10.5281/zenodo.NUMBER to --all. The DOI must identify the exact ZIP.

To reproduce D1 with a new output directory:

~~~sh
python -m pip install -r docs/requirements/scalar.txt
python wxbench.py run --tasks D1 --cache ../observations --out ../wind-run
~~~

Expect 671 verified calls and 4.369873 nT ridge RMSE. For training, use the same cache from the ml directory with python prepare.py --all --cache ../../observations --out full.

## Rights and citation

NASA SPDF provides a [CC0 default with exceptions](https://spdf.gsfc.nasa.gov/data_use_policy.html). We found no contrary redistribution provision in the linked product descriptions. We rely on that default for these NASA numeric series only. Retain credits and cite the data, teams, provider, edition and access date. No agency endorsement or guarantee of suitability. No blanket license applies to the other benchmark inputs.

* Wind magnetic field, 202 monthly files. Credit NASA GSFC Space Physics Data Facility, Wind MFI team and PI Dr. Adam Szabo. [Product notes](https://cdaweb.gsfc.nasa.gov/pub/data/wind/mfi/ascii/1hour_ascii/00readme.txt).
* Wind merged, 17 annual files. Credit GSFC/SPDF, CDAWeb, OMNIWeb/COHOWeb and Wind MFI and SWE investigators. [Product notes](https://cdaweb.gsfc.nasa.gov/pub/data/wind/coho1hr_magplasma/ascii/aareadme_wind_coho).
* Parker Solar Probe merged, 8 annual files. Credit GSFC/SPDF, CDAWeb, OMNIWeb/COHOWeb and the PSP SWEAP/SPC and FIELDS teams. [Product notes](https://spdf.gsfc.nasa.gov/pub/data/psp/coho1hr_magplasma/ascii/aareadme_psp).

The manifest gives original URLs and SHA-256 values. Hashes refer to the unchanged ASCII files. Some annual series end before December. A longer or reprocessed file is a different edition. The benchmark code license does not relicense observations.

## Other inputs

The exclusions here apply to the Wind and PSP ZIP alone. See [Inputs](INPUTS.md) for the separate Solar Orbiter and SWPC files and [Access](ACCESS.md) for the combined workflow.

The [routing manifest](snapshot.csv) covers 357 external roles and 342 distinct files. Fifteen OMNI2 files serve both D2 and the proxy. The two bundled JPL vector tables are outside this count. The 227-file archive is optional. With it, D1 requires zero additional observations, D2 needs 16 OMNI2 files and D3 needs six Solar Orbiter files. The proxy still uses 108 inputs, 93 additional after D2. This leaves 115 distinct provider files across both paths. A hash mismatch is a failure, not a license to update the benchmark.

| Product | Decision for this snapshot |
|---|---|
| OMNI2 including provisional Dst | Provider only. Credit WDC Kyoto and the contributing observatories. Follow [Kyoto conditions](https://wdc.kugi.kyoto-u.ac.jp/wdc/Sec3.html). No commercial use of indices. |
| Solar Orbiter PAS | Provider only. Coverage by NASA's default was not established for ESA and team inputs. |
| SWPC magnetic field and plasma via ISWA | Provider only. [NWS reuse](https://www.weather.gov/disclaimer) has exceptions. We have not established independent clearance for these aggregated ISWA responses. |
| GFZ Kp and NOAA forecast fields from SWPC, NCEI and IEM | Existing D7 numerical fields retain [their attribution](../examples/ml/RIGHTS.md), including [GFZ CC BY 4.0](https://kp.gfz.de/en/about-kp). No new archive of reports or labels. |
| D5 event records and D6 Canadian flux | No new distribution. Keep [product-specific terms](../SOURCES.md). |

See [ACCESS.md](ACCESS.md) for the original, provider-only path. The manifest contains URLs and digests, not the restricted observations. The presence of a file on a public server does not decide redistribution rights.
