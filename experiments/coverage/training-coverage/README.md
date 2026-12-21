# Can training on incomplete inputs help on those dates?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

The calendar experiment keeps the original fit fixed. Here we also change the training support. We published the [comparison plan and eligibility code](.) after counting eligible histories and before fitting the expanded models. We knew the original scores. These are the same public verification dates.

## Reproduce

Use the [Python 3.11 environment and CPU replay](../../support/reproduce/VERIFY.md). To add this study to an earlier 67-table run, start with an unused `RUN/training` directory. The first command below requires no new observations. The second fetches any missing score references. Use `--cache` with the first command if the observation cache is separate.

```sh
python -B experiments/training-coverage/run.py --run .replay/audit
python -B reproduce/compare_results.py --training --run .replay/audit --reference .replay/audit/inputs/expected --download --out .replay/checked-training.json
```

[Membership](membership.py) reconstructs the original training cases. [Fitting](fit_support.py) verifies the old predictions and writes all direct forecasts with a checksum before [scoring](score_support.py). [Verification](check.py) checks the masks, refits the trees, uses separate least-squares solutions and recomputes all block or orbit draws. Model files contain no test labels. Generated observation files stay local.

## Four comparisons

Each fit yields two services. A uses the broader input rule. B issues only with the original inputs and falls back otherwise. Compare the registered training set with one that also contains earlier incomplete histories with a valid target. The training expansion keeps the same model family, hyperparameters, test schedule, input rules and fallback predictions. D1 uses training feature means, D2 uses native tree routing and D3 uses speed at t−2 hours. D3 requires that value in training and at issuance.

| Test | Registered A | Expanded A | Change in A, paired 95% interval | A − B before → after |
| --- | ---: | ---: | ---: | ---: |
| Wind (nT) | 4.363 | 4.359 | −0.004 [−0.032, +0.025] | −0.340 → −0.339 |
| Dst (nT) | 21.941 | 22.016 | +0.075 [+0.015, +0.152] | −0.694 → −0.661 |
| Solar Orbiter (km/s) | 98.930 | 98.794 | −0.135 [−0.863, +0.636] | −1.136 → −1.050 |
| Parker Solar Probe (km/s) | 85.000 | 85.642 | +0.643 [+0.333, +0.914] | −1.498 → −1.429 |

Scores are RMSE on measured dates. A negative change favors expansion. The default backup is persistence on Wind and Dst, 400 km/s on D3. Within a fit the two services agree wherever both issue. Refit effects can also occur on those common dates.

* **Training time.** The original near-Earth fits omit 2020 and 2021. Keep the gap and its surrounding buffers. For D1 the last fold adds 262 histories including 79 beyond its old training endpoint. For D2 the first fold adds five such later hours among 1,840 additions. Omitting all additions beyond the last original training issue in each fold changes the Wind and Dst effects to −0.003 and +0.067 nT. Removing the May 2024 storm from testing leaves a +0.090 nT Dst change in the primary fit.
* **Backup.** With Dst-only Ridge filling misses, the A − B gap moves from −0.160 [−0.309, −0.036] to −0.128 [−0.284, +0.007] nT. The paired change is +0.032 [+0.004, +0.068] nT. Restricting the training end gives +0.025 [−0.011, +0.063] nT. These changes are small and sensitive to the training rule. The pointwise intervals condition on the fits.
* **Transfer.** Adding 51 and 18 training issues introduces no new source orbit. Even after expansion the two full-schedule Solar Orbiter MSE gaps have opposite signs, [−187.13, −71.99] and [+108.88, +142.55] (km/s)². On PSP both remain inconclusive. This tests dependence on training support within the same orbits.

## Post hoc check on the full calendar

We added [scheduled.py](scheduled.py) after inspecting the measured comparisons. It compares expanded and original A on all dates and asks how the A − B gap changes on the MSE scale. For that interaction, the difference between fits cancels where both serve or both abstain. Only the A-only dates matter. The fallback cancels there because its values are fixed between fits. This identity concerns MSE. The change in RMSE gaps can still depend on the backup.

On PSP, the measured training effect remains positive on removing each orbit (+0.561 to +0.731 km/s). On all 818 scheduled dates the expanded-minus-original A difference can range from −220.87 to +493.43 (km/s)² for speeds in [125, 1000] km/s. The direction is unresolved. For Wind, allowing arbitrary nonnegative field magnitude leaves the MSE comparison unbounded in both directions. The corresponding full-schedule MAE gap lies in [−0.032, −0.006] nT. Changing the loss changes what can be concluded.

These comparisons quantify sensitivity to training membership. They do not separate the contribution of extra sample count, temporal composition and missingness. The task calendars and primary fits remain fixed. See the six result tables.
