# Frozen Wind and Parker Solar Probe inputs

## Quick start

From a checkout containing [snapshot.py](../snapshot.py) and [the archive](../kits/SpaceWx-Wind-PSP.zip), use a fresh environment. The first two commands after installation need no provider connection.

~~~sh
python -m pip install -r docs/requirements/scalar.txt
python snapshot.py --cache ../observations
python wxbench.py run --tasks D1 --cache ../observations --out ../wind-run
~~~

Expect 671 verified calls and 4.369873 nT ridge RMSE. For the smaller [starter](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/45a5bb48d4c20a1daea71b50c39db5aaf7e03738/kits/SpaceWx-Bench-Start.zip), copy snapshot.py beside wxbench.py and add **--download**. After reviewing the terms below, one command prepares all external inputs including the proxy.

~~~sh
python snapshot.py --cache ../observations --download --fetch --proxy
~~~

Use **--check-all --proxy** without download or fetch to verify the populated cache with the local snapshot. Choose a clean directory if a file conflicts. Reuse this same cache with the ML kit via **python prepare.py --all --cache ../observations --out full** from a sibling folder. This optional archive does not alter the starter or any forecast calendar.


These 227 unchanged NASA SPDF files cover all 219 external D1 inputs and the eight PSP annual inputs for D3. This snapshot preserves the editions used to compute the published scores. It does not establish what a real-time user received. The D3 receipt JSON files describe exact provider bytes and are not extra observations.

Use Python 3.11 or 3.12. From a SpaceWx-Bench checkout run **python snapshot.py --cache ../observations**. This uses the bundled archive in kits. From the pinned starter with snapshot.py copied beside wxbench.py, add **--download** to obtain the same archive. To use a separate local copy pass **--archive PATH**. Only **--fetch** authorizes upstream fallback and retrieval of the remaining D2 and D3 inputs. Add **--proxy** to include historical proxy inputs. D1 alone works offline with the archive.

After extraction you can also copy the D1 and D3 folders into an empty observations directory. Keep their filenames intact. Install the scalar requirements, then run **python wxbench.py run --tasks D1 --cache ../observations --out ../wind-run** from the checkout. Use an unused output path. Only the listed public files are covered by this notice. Never republish a populated user cache.

## Rights and citation

NASA SPDF provides a [CC0 default with exceptions](https://spdf.gsfc.nasa.gov/data_use_policy.html). We found no contrary redistribution provision in the linked product descriptions. We rely on that default for these NASA numeric series only. Retain credits and cite the data, teams, provider, edition and access date. No agency endorsement or guarantee of suitability. No blanket license applies to the other benchmark inputs.

* Wind magnetic field, 202 monthly files. Credit NASA GSFC Space Physics Data Facility, Wind MFI team and PI Dr. Adam Szabo. [Product notes](https://cdaweb.gsfc.nasa.gov/pub/data/wind/mfi/ascii/1hour_ascii/00readme.txt).
* Wind merged, 17 annual files. Credit GSFC/SPDF, CDAWeb, OMNIWeb/COHOWeb and Wind MFI and SWE investigators. [Product notes](https://cdaweb.gsfc.nasa.gov/pub/data/wind/coho1hr_magplasma/ascii/aareadme_wind_coho).
* Parker Solar Probe merged, 8 annual files. Credit GSFC/SPDF, CDAWeb, OMNIWeb/COHOWeb and the PSP SWEAP/SPC and FIELDS teams. [Product notes](https://spdf.gsfc.nasa.gov/pub/data/psp/coho1hr_magplasma/ascii/aareadme_psp).

The manifest gives original URLs and SHA-256 values. Hashes refer to the unchanged ASCII files. Some annual series end before December. A longer or reprocessed file is a different edition. The benchmark code license does not relicense observations.

## Other inputs

The [routing manifest](snapshot.csv) covers 403 external roles and 388 distinct files. Fifteen OMNI2 files serve both D2 and the proxy. The two bundled JPL vector tables are outside this count. The 227-file archive is optional. With it, D1 requires zero additional observations, D2 needs 16 OMNI2 files and D3 needs six Solar Orbiter files. The proxy still uses 154 inputs, 139 additional after D2. This leaves 161 distinct provider files across both paths. A hash mismatch is a failure, not a license to update the benchmark.

| Product | Decision for this snapshot |
|---|---|
| OMNI2 and ISWA quicklook Dst | Provider only. Mixed sources and [Kyoto conditions](https://wdc.kugi.kyoto-u.ac.jp/wdc/Sec3.html). Contact WDC Kyoto before publishing or presenting work using quicklook Dst. No commercial use of indices. |
| Solar Orbiter PAS | Provider only. Coverage by NASA's default was not established for ESA and team inputs. |
| SWPC magnetic field and plasma via ISWA | Provider only. [NWS reuse](https://www.weather.gov/disclaimer) has exceptions. We have not established independent clearance for these aggregated ISWA responses. |
| GFZ Kp and NOAA forecast fields from SWPC, NCEI and IEM | Existing D7 numerical fields retain [their attribution](../ml/RIGHTS.md), including [GFZ CC BY 4.0](https://kp.gfz.de/en/about-kp). No new archive of reports or labels. |
| D5 event records and D6 Canadian flux | No new distribution. Keep [product-specific terms](../SOURCES.md). |

See [ACCESS.md](ACCESS.md) for the original, provider-only path. The manifest contains URLs and digests, not the restricted observations. The presence of a file on a public server does not decide redistribution rights.
