# Full-roster fallback comparison

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Freeze before computing scores. On all fixed public C1 and C2 origins, use the registered Surya-plus-scalar forecast when it exists and the registered scalar reference forecast otherwise. Compare this fixed routing rule with the same scalar reference everywhere, using the R2 paired calendar bootstrap. Pick the routing branch only from membership of the registered issued forecast CSV, before reading targets. Report the achieved full-roster RMSE and the decomposition of its squared-error difference by issue availability. This estimates historical performance with a fallback and the observed issuance mask. It cannot estimate how Surya would have performed on its missing issues.
