# SpaceWx-Bench · When Do Forecast Updates Help?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

[Paper, 8 pages plus references and appendices](../../../paper/SpaceWx-Bench-KDD-2027-preview.pdf) · [Six tasks and source requirements](../../decisions/START.md) · [Checks and hashes](platforms.json)

**Would you add another sensor, keep an update during outages or act on more warnings?** Hold the prediction deadline and target fixed, replace one component, and keep the alternative available at that time. A missing input calls for a backup. A missing verification calls for a bound or an explicit change of population.

| Question | What the comparison tells us | Reproduce |
|---|---|---|
| Which observation adds more? | D2 storm presence benefits more than entry in all 28 contrasts. Both block analyses support 24, or 19 after scaling by old-forecast error. | [Paired evidence](../../decisions/RESULTS.md#two-definitions-of-a-storm) |
| Can the user rely on that gain under a loss budget? | In D6, separate lead minima miss 27 of 240 shared passes. The other 933 of 960 decisions agree. The misses occur in two of five periods. | [Full grid](../../decisions/results/choices.csv) · [Exact weight viewer](../../support/scoring/SCORING.md) |
| Would warnings improve at equal false positive rates? | In D4 the extra 31 storm days at a fixed Kp threshold shrink to 1.775 expected days at 5% FPR. No later D4 or D5 detection contrast clears both simultaneous bands. | [Scores and caveats](METHODS.md) |
| Can the spacecraft result be stratified? | Reading updates help on both sides of 0.5 au for all six Solar Orbiter orbits. Coverage and orbital phase preclude isolating a distance effect. | [All orbit cells](results/orbit.csv) |

## Try your own probabilities

Extract the [Decisions kit](../../../kits/SpaceWx-Bench-Decisions.zip) into a new directory. At its root use CPython 3.11.

~~~sh
python -IBS experiments/decisions/participant.py reference demo
~~~

[Change one function](../../decisions/README.md) to predict Kp at 24, 48 and 72 hours. Compare your result with the model alone and the two calibrated forecasts. A submitted file must cover every key, including targets beyond the bulletin's reach. Check the 36 rows in demo/comparison.csv and keep the prediction hashes. Test labels are public. These exercises cannot guarantee blind evaluation.

## Audit the paper

1. Run [Decisions](../../decisions/README.md#recompute-the-entire-supplement) on the untouched kit for D2, D6 and the example in Section 8. This also checks all input keys, negative cases, two paired block implementations and forward versus reverse outage optimization.
2. Extract [Alerts](../../../kits/studies/SpaceWx-Bench-Alerts.zip) separately. Follow [METHODS.md](METHODS.md) to reproduce daily forecasts, ROC diagnostics, historical decision rules and orbit summaries for Appendix L. Rebuilding the D3 join requires the restricted historical files.
3. See the [study index](../../../docs/REPRODUCE.md) for the other numerical comparisons. The [layout checker](check_review_pdf.py) uses PyMuPDF 1.26.5. Exit code 2 indicates pending bylines.
