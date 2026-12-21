# Matching the fitting population and checking Dst versions

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This is a supplement to [the fixed comparison](protocol.md). The minute/hour coverage counts triggered it. No new forecast had been fitted and the new test matches and scores had not been computed. Prior single-lead and OMNI results were known. Retain every original rule and failure.

The complete 60-minute rule admits **zero** hours in the original training period. Report its raw calendar overlaps with O. Do not fit this model, issue a forecast from it or impute scores. Under the 45-minute rule about 1,800 training histories are complete, compared with about 15,000 for O. A strong difference in the fitted training populations could make the test comparison difficult to interpret.

1. In an additional matched fit, train M45 and O on exactly the same hours for which both training histories are complete (at least 500 are required). Use each model on its own test stream. The current native backup comes from the matched fit. For the inclusive backup retain the all-issue fit for each stream. Means are unchanged. Compare on the same dates and with the same uncertainty rules as the main analysis.
2. The MagNet and OMNI2 Dst keys may identify different revisions. After all forecasts and routes are sealed, compare the test labels at equal hour keys. For every full aligned service comparison, report a sensitivity using the Dst field of the locked OMNI2 files in the same hour. Report missing keys, count changes and scores with each target product. Never use either series for test inputs. The two series have a common physical source. They are not independent measurements. Leave the main scores on MagNet unchanged.
3. The block containing the earlier 2003 clock check has a zero-based index of 32. Mark it in the full deletion record. Determine it by its UTC bounds. The 39 original blocks in test_a are followed by a partial block here.

## Forecast file

The first four columns are `segment,lead,issue_utc,target_utc`. The target is the UTC hour key, with the underlying interval convention in the protocol. `mean` is the training-label mean by lead. The prefixes M45, M1 and O name the original input streams. PM and PO denote the two matched fits. For MM, MO, OM and OO, the first letter names the model (M is M45), the second supplies the feature values and both streams must have the hour. `_emit` gives the gate, `_native` the strict-history model's numerical output and `_inclusive` the all-history fit. A direct forecast exists only at `_emit=1`. The file contains forecasts, never test outcomes.

The common-mask paths are M45 → MM → MO → OO → O (values first) and M45 → MM → OM → OO → O (fit first). Decompose M45 minus O using each successive difference in that orientation. Report each path. They are changes under specified interventions on the available archive, without any assumption that the streams would be simultaneously delivered in practice.
