# Can we recover missing D3 observations from the instrument files?

[Design fixed before opening the samples](design.md) · Counts and errors · [Simulated verification outages](../review/README.md)

The original 00 UTC D3 calendar has 572 missing target speeds. In the comparison of relaxed and strict AR under the same fallback, 520 drop out of the squared-error difference because the two predictions coincide. This leaves 52 potentially consequential targets. We used NASA SPDF's dated listings for the collections identified by [PSP COHOWeb](https://omniweb.gsfc.nasa.gov/coho/form/psp.html) and [Solar Orbiter COHOWeb](https://omniweb.gsfc.nasa.gov/coho/form/solo.html).

| Test | Dates | No listed file | No record in hour | No nominal record | Any eligible sample | All 4 quarters |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| PSP missing | 51 | 12 | 16 | 23 | 0 | 0 |
| PSP matched controls | 40 | 0 | 0 | 0 | 40 | 23 |
| Solar Orbiter missing | 1 | 1 | — | — | — | — |

Each control is the closest measured time on the same orbit, deduplicated. The last column is a subset of the preceding one. Quarters are consecutive 15-minute bins. The Solar Orbiter arm stopped at the directory screen.

For PSP we read 18,916 records in the target hours with data. None had `general_flag == 0`. Of 20,575 control records, 3,413 passed that flag and 3,390 also passed the physical limits. For each of the 23 fully supported controls we compared the mean accepted radial speed to the hourly value. All errors were below 0.045 km/s (median 0.0253). These controls do not meet the prespecified minimum of 30. No missing target supplied even a single eligible sample.

**No interval changed.** This is a retrospective check of the parent product, limited to the pinned versions and the stated quality rule. The archive cannot tell us whether a measurement from a different instrument would be useful. A simulated reveal assumes a valid measurement can actually be recovered.

## Run

Start in the [Python 3.11 replay environment](../../../support/reproduce/VERIFY.md). Add the optional CDF reader. If you ran the paper command, skip the D3 line and substitute `.replay/audit` for `.replay/d3`.

```sh
python -m pip install --no-deps cdflib==1.3.6
python reproduce/run_calendar.py replay --dataset D3 --example --run .replay/d3
python experiments/time-transfer/parent-archive/test_audit.py
python experiments/time-transfer/parent-archive/replay.py --run .replay/d3 --cache .replay/spc --out .replay/parents
```

The last command verifies six public study files, checks 79 SPC CDFs (133,062,493 bytes), reconstructs targets and matched controls from the registered D3 ledger, and recomputes the hourly counts two ways. `audit.py` converts each epoch to a UTC datetime. `check.py` converts the window boundaries to integer TT2000 times and recounts 39,491 samples. Both reports must match the published bytes. The ledger must match the fixed release in the design.

For a repeat without network access, keep the CDF cache, change `--out` to a new directory and add `--offline --study .replay/parents/study`. You can also supply `--archive` with the [materials ZIP](https://codeload.github.com/ZubinZhou/SpaceWx-Bench/zip/1ab930596c1c2c7600b2f70724ba9308238f9bf1) instead of `--study`. A changed file, failed transfer or conflicting duplicate stops the check. Use `--workers 1` for sequential retrieval.

Credit the SWEAP team, Parker Solar Probe, the Solar Orbiter SWA team, NASA SPDF and COHOWeb. The [SPC release notes](https://sweap.cfa.harvard.edu/spc_data_release_notes.pdf) describe quality flags and limitations. Daily science files stay in your local cache.
