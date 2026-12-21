# Bring a pair of forecasts

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Suppose a forecast of a target is available. A revision arrives before the same decision deadline. A participant may want to know whether adopting any specified share of that revision improves the completed forecast, even when the outcome is disputed. The file format below works with any scalar quantity in one common unit and loss.

## Run the three-row example

From this directory run CPython 3.11 with no third-party packages.

```sh
python -IBS certificate.py seal example/pair.csv sealed.json
python -IBS certificate.py verify example/pair.csv sealed.json example/limits.csv result.json
python -IBS certificate.py verify example/pair.csv sealed.json example/limits.csv absolute.json --metric absolute
python -IBS test_cases.py
```

Use fresh output files. The first command never opens a verification file. In the example the first outcome may be 0 or 1 and the other two are known. Quadratic gain at a full update ranges from −1/6 to 1/6. Every fraction strictly between 2/9 and 7/9 beats both holding and fully adopting the revision for either outcome. At one half, improvement over each endpoint is at least 5/48. This cannot determine the best action for a future case.

## Supply a model

1. Define a target calendar and weights without looking at the verification values. At each decision, compute two final forecasts. The old one can use a fallback. The new one may reuse the old one on an abstention. Include every scheduled comparison in the same units. Never drop a difficult case when one model cannot issue. Keep a separate record of training windows, publication clocks, transformations and fallback choices.
2. Emit the UTF-8 [forecast schema](example/pair.csv) with this exact header. Give each row its own `case`. The same `target` means one shared outcome, including when two deadlines refer to it. Use distinct identifiers for different physical quantities or bins. All times are UTC to seconds, for example `2025-01-01T00:00:00Z`. The two ready times describe the availability of the completed numerical forecasts and must be no later than the decision. The deadline cannot follow the target start. `old`, `new` and `weight` are finite numbers, written as decimal numbers or integer fractions. Specify positive weights, which are normalized by their sum. For equal orbit weighting, give each of its n cases weight 1/n.
3. Seal the file. Make the receipt available to the verifier before releasing labels. A local checksum detects later edits when the original receipt is retained. It cannot certify the completeness of the participant's calendar, the contents of a model's training set, the actual receipt time or lack of prior knowledge. Those require external checks.
4. Supply [one row per target](example/limits.csv) with the same identifier and time. Use equal low and high for a known value. A disputed binary target uses 0 and 1. Quadratic mode needs finite endpoints. Absolute mode also accepts `-inf` and `inf` for missing unbounded measurements. Do not pass a domain cap without justification. Bounds on individual targets are assumed jointly attainable across different keys, subject to the equality of repeated keys.
5. Check the result on the original support. A positive gain means lower loss from updating. `half` compares the midpoint against old, `finish` compares new against the midpoint. `interior_beats_old` and `interior_beats_both` are open intervals on (0,1). A null value means no strictly qualifying interior share. At exactly one use `gain_low` to test improvement over old. Absolute mode reports the three contrasts only. Do not compare the sizes of scores in different units.

## Why the certificate works

For case i let a be the old forecast, b the new forecast, d = b − a and y the target. Use fixed nonnegative weights summing to one. Let G be the mean reduction in squared loss from a to b, and V the mean square change. The gain of share t is

```text
G(t) = t G + t (1−t) V
G(t) − G(s) = (t−s) [G + (1−t−s) V].
```

G is affine in each verification. For each target k, first sum the coefficients 2 w d over every row that uses it. Select the lower endpoint of y for a nonnegative coefficient and the upper for a negative one. This gives L, the exact minimum of G. Reversing the choices gives the maximum U. The same assignment realizes the lower curve for every increase from s to t. Allowing each copy of a target to choose a different value can exaggerate uncertainty. For example, equal and opposite updates of one target can cancel the entire coefficient.

If V is positive, a share t strictly inside (0,1) beats the old forecast for every completion exactly when t < 1 + L/V. It also beats the full update exactly when t > U/V. Intersect both inequalities with (0,1). If V vanishes all fractions tie. To require success under multiple specified services, intersect their individually guaranteed sets. This suffices for the universal statement even if the services have different adverse witnesses. For a *difference* between services group the signed coefficients across the two services before minimizing. One cannot generally subtract their separate extremes.

For absolute loss the signed difference is monotone in y with direction determined by d and constant beyond the interval between predictions. An unbounded adverse endpoint can be evaluated at the outer prediction. Repeated targets with opposed directions require a more general piecewise calculation. This tool rejects them in absolute mode. See the earlier repository's `benchmark/absolute_bounds.py` for a more general single-pair loss comparison.

## Check real decisions

After the public replay, `services` contains eight sealed schedules from the two D5 services and four periods. The scheduled forecast values and keys are real archive projections. The old and new choices are evaluated at the same midnight, which here equals the start of the target. The fallback is available by construction. The receipt time fields in this example encode archive proxies, not network latency measurements. `labels/summary.json` reports both uncertainty sets. Every file can be regenerated independently of the study's numerical scoring code.

```sh
python -IBS label_demo.py prepare OUT/midnight/midnight.csv fresh-services
python -IBS label_demo.py score MAIN fresh-services fresh-checks
```

Replace `OUT` by the replay directory and `MAIN` by the repository root or extracted kit root. The demonstration at 3/5 was chosen after seeing the overlap. It illustrates a certificate on one calendar. A constant share did not work uniformly across the other periods. Threshold choices can still be worse within the certified set.
