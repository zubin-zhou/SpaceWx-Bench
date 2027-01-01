# Does training with extra gaps help when the new feed changes?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This is an additional retrospective check, fixed after the [controlled removals](resilience.md) and [two-stream recovery tests](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/generalization/streams/protocol.md). We have seen those results and the underlying weather. We use the same source cutoffs, 13 December 2026 15:09:54 UTC at the latest. We have not yet evaluated these annual models with the other archive. No refit, tuning, imported gap calendar, or new outcome labels.

## Forecasts and clocks

Use the 48→24 h comparison of [the observations study](protocol.md). Keep fixed the old OMNI2 inputs (including Dst), the alternative D update, the targets, the annually trained parameters and all natural gaps. Test only the **new** solar wind input. We transfer OMNI-trained predictors without adaptation. We do not transfer the earlier MagNet forecast models. Use the same four outcomes as for the training-with-gaps experiment. Never read the MagNet Dst file. Earlier years can enter later fits via OMNI under the historical delay convention. This is a chronological replay and makes no generalization claim about an unseen solar cycle.

Use the three distinct MagNet test segments (2001-06-01 to 2004-05-01, 2011-01-01 to 2013-06-01 and 2019-06-01 to 2020-11-01, end exclusive). Within the existing annual grid keep each target `v` on which the earliest old input `v−73`, earliest additional delay check `v−52`, and all targeted intervals through the end of the Kp bin are inside the segment. Annual resets still apply. Report the number of otherwise possible three-hour grid points, the number excluded by each boundary, and all kept points regardless of input coverage. Report each segment separately. With three-hour alignment the last bin ends right at the segment boundary. No pooling across gaps in the public test periods.

Use the released archive of real-time solar wind in [MagNet](https://doi.org/10.1029/2023SW003514), the public file named `private.zip`. Validate values against `streams-inputs.json`, including all 1, 45 and 60 jointly valid minute gates. Compute four hourly means over the same valid minutes, with the units and axes in the paired-stream study. The primary feed requires 45 such minutes. Compare with one minute and the stricter 60-minute rule. Use the same 24 bins with starts from `v−49` through `v−26` as for OMNI2. Also lag the whole MagNet window by three more hours (ending at `v−29`), a separate age sensitivity. The physical times of an L1 observation and an OMNI field can differ. Equality of keys is a declared alignment, not evidence of the same parcel, propagation time, latency or real-time delivery.

## A paired change in four steps

Construct the following forecasts for each gate and lag. Never use a later input to restore an earlier one. For the lagged comparison intersect by feature position, so the age shift is part of the numerical change.

1. O uses the original four OMNI channels with their individual observed flags. Verify the original outputs.
2. OI withholds further O measurements where the corresponding MagNet cell is absent.
3. MI puts the MagNet values into **exactly** the positions admitted by OI.
4. M uses every jointly admitted MagNet hour, independently of OMNI presence.

The M−O change equals (OI−O) + (MI−OI) + (M−MI) on a fixed set of cases. The middle contrast changes values at fixed support. The outer two describe restrictions and additions. The path is a scoring diagnostic, not a causal decomposition. The presence-only tree must give identical predictions in the middle comparison. For M60 in the first segment all new cells must be missing, and the empty-window fallback must equal the old predictions. A pre-computation check of the released input manifest corrected an earlier draft's assumption that all three test segments lacked 60-minute hours. The other two segments have 2,158 and 7,849 such hours. Keep all three.

## Reports

For O, OI, MI and M evaluate ordinary W, presence flags only, each of the three seeds of intact and dispersed gap training, their respective means, the old and D references, and ordinary W with fallback on any gap or on an empty new window. Retain **all** dates. Show coverage and all four scores. Use the same estimator settings as in [the controlled stress test](resilience.md).

Primary comparison is Dst RMSE of the intact-pattern mean minus ordinary W with M45 (no extra lag), in each segment. Include intact minus dispersed, single-seed controls, W versus old, and comparisons against both fallback rules and D. Report the full feed-change path for each method. Intervals are paired 28-day within-year block percentiles (10,000 draws). Give a simultaneous sensitivity band for the three primary comparisons, using independent resampling in the disjoint segments and one maximum over the three standardized absolute deviations. Show the number of informative blocks. With few years or little real downtime any extrapolation to severe omissions remains conjectural. Seal all predictions before joining outcomes. Rebuild the minute panels, tree traversals and tables independently.
