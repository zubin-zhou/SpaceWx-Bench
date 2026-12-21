# Clock inventory after a stopped Solar Orbiter check

The [support study](design.md) stopped on the control hour starting 2025-10-03 at 12 UTC. Of 2,766 rows, 29 pairs have identical TT2000 epochs and disagree on both the radial velocity and density. Do not keep either member, combine records, or report any science-mode, quality or physical-range result from that study. Its stop is final. The first 46 file-backed hours, including the failing control, were encountered in its original order. At this point the collection is cached, but we have not tabulated full-sample clock availability.

## A smaller question

Is there even a time stamp in the archive for the mathematically relevant targets? This is a **post hoc inventory**. The presence of one time stamp never implies a usable verification.

* Retain the identical 40 possible target times, 40 matched control hours and 49 fixed files. Seven targets had no daily file and all remain in the denominator.
* Read only the `Epoch` column of each available file. Count distinct times in each half-open UTC hour. If two rows share an epoch, that time exists exactly once in the time index. Never access their physical values, infer how to handle the measurements, or select a preferred record.
* Recount by integer TT2000 bounds and by UTC timestamps, stopping on any conflict in clock membership. Report the numbers with at least one time, with all four 15-minute bins represented, and with duplicate epochs. Count the schedules containing at least one target hour with any time stamp as an optimistic upper bound on the number of the 16 schedules with archive support. Keep present, absent and unknown distinct. A failed download or changed file halts this check.
* No reading, proxy, fallback, missing-label interval or benchmark outcome is altered. This inventory does not restart the halted study or test the quality of this product.
