# When are multiple forecasts separate evidence?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

A follow-up curation check. All seven-slot results, including agreement of the reported Ap and the transformed Kp forecast to within half an Ap unit, are known. The RSGA and alternative US product analysis is also known. This check uses **forecasts only**, including late archived copies. Never backfill a missing operational decision with a value inferred here. It addresses possible duplication and cross-task leakage if a user splits by row.

- Test whether the daily number can be reconstructed by rounding the eight-bin average. Count all exact halves and examine all three common conventions (half up, half to even, half down). Repeat after coarsening each Kp forecast to an integer. Retain a count for values outside the nearest-integer set.
- Cross-reference each scheduled evening forecast with the RSGA and the daypre forecasts on the same nominal day for the same target. Distinguish a gap in the second product's schedule from an unusable copy. Compare exact daily numbers and clock order on the common cases.
- Match the next nominal 00:30 forecast (2.5 hours later) and the earlier 12:30 forecast (9.5 hours earlier) where their two future days overlap. Compare both the eight-bin paths and the Ap values they imply. At each lead require both neighbors as an additional control for changes in which days are available. Counts of equal values do not prove which files were copied or the internal process at NOAA.
- Report separate 2023–25 and January–September 2026 target panels and all three leads. Any release, file or target shared across a split should be addressed explicitly. The seven-slot comparison includes a second 2026 check starting January 4 for that reason.

Kp to ap lookup follows [GFZ](https://www.gfz.de/en/section/geomagnetism/data-products-services/kp-index/related-indices). An average of eight deterministic ap values is a transformation of a forecast. It need not be the optimal forecast of daily Ap.
