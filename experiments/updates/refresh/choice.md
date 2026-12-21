# Which stream should a service refresh first?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This task uses the thirteen-view design in [protocol.md](protocol.md). We specified the comparison after starting those fits and checking the GPU training loss, before computing any of their test scores. It is an exercise in allocating a **single** update. It does not measure the cost, latency or feasibility of buying an observation. Data, learners and cutoffs stay fixed. No extra fitted prediction models.

At each old→new pair (72→48, 48→24, 72→24) a service holds the old 24 h history. It can add either the new Dst history D or the four-channel solar wind history W. Use one choice across the four tasks and all issued predictions under a given model family. Count the two bundles as equally costly for this exercise. The number of scalar features differs. Every issued prediction still uses the model fitted for the information it receives. Do not infer the new bundle's coverage before requesting it.

At the previous year's 5 December cutoff, commit to a probability `p` of purchasing D. This probability can depend on the lead pair and whether **all 120 earlier measurements were present**. The latter status is observed before selection. It cannot depend on verification, the next history's actual coverage or the predicted values under either prospective view. A single Bernoulli draw would choose the input for all four tasks. Evaluate the expected squared loss analytically by mixing losses `p LD + (1-p) LW`, then take the square root for point tasks. Interpolating predictions would require both sets of measurements. This task provides no input-dependent recommendations within the specified strata.

## Equal access to validation

Each decision year Y in 1980–2026 uses Y−5 through Y−1 as prior trials. Require their common `v+4` release strictly before the December cutoff. Use the prior annual out-of-training predictions. The first five years supply initialization. The withheld 2026 period ends on September 30. Each learner (tree, linear and average attention predictions) uses its own earlier losses, on exactly the same dates. Compare:

1. Always D, always W, and equal probability. Also report the old forecast and the two-bundle update for context. Neither is in the one-bundle comparison.
2. Minimize the largest of four normalized regrets, once over the pooled training sample. Repeat separately by known older completeness. If one cell has no training examples, use the pooled rule.
3. Show what training four separate selectors would suggest, each picking its own lower-loss bundle (probability 1/2 on a tie), separately by the older status with the same pooled backup. This is a reference that can violate the common-choice constraint. It uses no future observations.

Regret on the validation set is relative to each task's better fixed bundle. Divide by the old model's squared loss on the **same** observations. Let `d_j=(LD_j−LW_j)/L0_j`, `A=max(0,max_j d_j)` and `B=max(0,max_j −d_j)`. With this normalization, the largest excess loss is `max(p A, (1-p) B)`. The minimizer is `p=B/(A+B)` with value `AB/(A+B)`. Use 1/2 and value 0 when A and B are both zero. If an individual task has zero old loss in a validation cell, use all older statuses together for that cell. If that also fails, use equal probability and disclose the case. Keep this simple algebra separate from any empirical learning claim.

## Measurement

Primary comparison here is the **status-dependent versus pooled** minimax choice for the tree at 48→24 over 1980–2025, reporting each task's native score separately. Give 28-day paired block intervals and resampled years as in the main study, conditional on policies. Report all three pairs, tasks, assessed years, predefined periods and learners, alongside the fixed and task-specific controls. Report the number of affected decisions and the actual probabilities. Do not tune the horizon, stratification or training span to evaluation results.

Also compute the retrospective minimum worst excess for a **single constant probability over the whole evaluation period** and each task's contrast. Compare with block-based simultaneous sensitivity intervals on the four signed differences per pair. A bound from an identified contrast rectangle is conservative for simultaneous directions. Clip negative endpoints of lower bounds at zero and never claim an exact sampling guarantee. This check describes a constraint on fixed mixtures, not a floor for a changing strategy. An annual decision may beat that comparator, and the independent validation choice may lose on test.

Release aggregate cell losses and a standard-library submission path. Verify all policies by a second implementation and check that excluding withheld losses changes no earlier decision. The public table enables hindsight. A dated declaration and a sequential interface cannot establish blind evaluation.
