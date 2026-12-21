# Scoring all issues with a scalar fallback

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Use the [fixed routing protocol](protocol.md). For every public D1 or D2 origin, choose the frozen Surya-plus-scalar forecast if available and the scalar reference otherwise. This route is determined before using the verifying value. The script rebuilds the two forecast vectors from the released CSVs and reference packets. It checks that the full-roster MSE difference equals the paired MSE difference on Surya origins times their coverage fraction.

    PLOT -B fallback.py --kit KIT --run REPLAY --out new_results.json

KIT is the extracted core benchmark, REPLAY is the completed benchmark run and PLOT is the plotting environment's Python. Both the original fixed reference reconstruction and the fresh online reconstruction gave the same JSON digest, 4bea7ed8bef1d0c50afc7430e5ba6e9a0c7f9e60ba267f424d3e6e0000fa6f02.

|Dataset|Issued by Surya|Filled by reference|Routed RMSE|Reference RMSE|Paired difference and 95% time-block interval|
|---|---:|---:|---:|---:|---|
|D1, Wind magnetic-field magnitude +72 h|346|145|4.7038 nT|4.6714 nT|+0.0324 [−0.0778, +0.1429] nT|
|D2, Dst +24 h|6,058|1,997|20.7201 nT|20.3331 nT|+0.3870 [+0.1364, +0.6705] nT|

The D1 interval includes zero. Routing to Surya when its input was available increased D2 error relative to the tree on this public archive. Both comparisons keep the same full denominator. The route inherits the archive's time-availability assumptions. See machine-readable scores.
