# Diagnosing the matched solar wind comparison

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

These checks follow inspection of the eight feed tables. On test_a, RTSW has more admitted hours and fewer opportunities to issue a strict current forecast. On test_c, the two archived Dst label products disagree. We retain those original results. Neither follow-up changes a forecast or chooses a new reporting window.

## From missing hours to missed updates

Take the first eligible +24 decision through the last on the common three-lead calendar. An invalid hour starting at u prevents a strict issue if u + 2 ≤ t ≤ u + 25, in hours. Count affected decisions by merging these closed intervals after restricting to the scheduled grid. Compare the result with direct filtering. Overlap between these exclusion intervals can let a feed with more lost hours support more complete windows.

- For M45, O, M1 and the ineligible M60 report numbers of bad hours, runs, longest run, windows lost, the sum of losses counted separately per hour, and redundancy in that sum. Separate all hours and the subrange that can affect the decision grid. Repeat the mask calculation on the full +24 grid without requiring two earlier issues.
- On the aligned calendar require earlier updates at 24 h and 48 h before the latest. For comparison with O at its original key, move the end of **RTSW only** earlier by 0, 1, 2 or 3 h. This represents extra waiting, with no use of observations after the original cutoff. Repeat on each of the three hourly phases of the 3 h cadence. The earlier slot and the newer slot shift together in terms of inputs. Use an identical eligible span under every delay within a phase. This deliberately loses a boundary row on some phases. Give the overlaps of missed and of recoverable updates for all choices. Do not re-estimate scores or optimize alignment. Propagation, processing and timing differences cannot be separated by this calculation.

## Dst label identity

Compare the 17 calendar months of test_c, 1 June 2019 to 31 October 2020, with monthly [final Dst](https://wdc.kugi.kyoto-u.ac.jp/dst_final/index.html) from WDC for Geomagnetism, Kyoto. The WDC [release notice](https://wdc.kugi.kyoto-u.ac.jp/dstae/) predates the cutoff. We inspected the header and availability date of June 2019 and August 2020. Require the exact month, provider version evidence no later than the historical cutoff, daily sequence and hour fields. Report full-hour matches to both archived products and check the 24 h aligned subset separately. The MagNet paper describes the challenge labels for 2017–20 as real-time values. Do not assume that the later OMNI2 versions equal Final before comparing.

Keep all months. Add a sensitivity partition for the [WDC warning](https://wdc.kugi.kyoto-u.ac.jp/dst_final/caution_fin_dst_20240724.pdf) about missing station observations in 2020. Check August 1–20 and September 9–23 together, and the complement, by target date, inclusive. Final indices for the entire year can be affected through the annual quiet-day model. A change in a score when switching label versions can therefore be associated with the archived values but cannot be assigned to a specific station. No individual target values or raw source files are distributed.
