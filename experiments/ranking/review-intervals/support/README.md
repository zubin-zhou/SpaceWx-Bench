# Solar Orbiter parent-product check

[Design](design.md) · Archive files and stop report · [Why these hours?](../README.md)

We fixed 40 targets for which a single recovered reading could potentially settle both rankings, plus 40 same-phase controls. The NASA SPDF listing lacked four of the 53 days, all for candidates, covering seven of the 40 hours. We downloaded the other 49 versioned daily files (267,463,032 bytes).

**The quality and physical-range audit stopped.** A control at 12 UTC on 3 October 2025 contains 2,766 records but only 2,737 unique times. At all 29 repeated times the two radial velocities and densities disagree. We do not select a record, average the pair or report a partial support estimate. This finding concerns one particular v02 archive file. It says nothing about the cause or the quality of this mission generally. We changed no verification or ranking.

## Reproduce the stopping condition

Use the [CPU environment](../../../support/reproduce/VERIFY.md) with `cdflib==1.3.6`. Obtain the small study directory from the numerical study kits. The following command assumes that checkout is beside the code, named `materials`.

```sh
python -B experiments/review-intervals/support/replay.py --study ../materials/companions/time-transfer/review-intervals/support --cache .replay/pas --out .replay/halt.json --run .replay/audit
```

Omit `--run` to check the published roster and CDFs alone. Use `--offline` with a populated cache. The wrapper runs the original `audit.py`, verifies the specific conflict and rechecks just that control. Only the exact expected stop generates a report. Any other failure aborts. The [subsequent clock inventory](timestamps.md) asks only about presence of time stamps.

## Separate inventory of time stamps

Of 40 candidate hours, seven have no daily file, 32 have a daily file but no time stamp in the specified hour, and one has at least one time stamp. The last hour starts at 01 UTC on 20 January 2026 in the later Solar Orbiter arc. All 40 matched control hours have time stamps. Exactly one of the 16 schedules could pass even this existence check. A time stamp says nothing about measurement quality or where the speed would fall in a decision interval. The [clock study](timestamps.md) is post hoc. It reads only `Epoch` and never restarts the stopped test.

After downloading the files with the previous command, run the following.

```sh
python -B experiments/review-intervals/support/timestamps.py --study ../materials/companions/time-transfer/review-intervals/support --cache .replay/pas --out .replay/timestamps.json --offline
```

The expected report SHA-256 values are `5bb8b3ce07c281c9c303a1aab2918c8208d98f394e4be790590428caa8d301ee` for the stop and `6aa9b98c76f8d4b2189f1f1ff2ac940630e05f580bd2044fd6cb8e2892c51b5a` for the time index. Windows and Linux each retrieved the inputs and reproduced both reports. The computations use NASA SPDF, Solar Orbiter SWA-PAS and COHOWeb. Consult the [team guide](https://swa-pas-data-user-guide.readthedocs.io/en/latest/products.html) and [data terms](../../../../SOURCES.md).
