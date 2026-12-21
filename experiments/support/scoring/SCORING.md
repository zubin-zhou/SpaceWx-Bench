# Try a different forecast

Paper and checks · [Complete scoring interface](../../../docs/REPRODUCE.md) · [Terms](RIGHTS.md)

## Test one weight

Extract [the Horizons study](../../../kits/studies/SpaceWx-Bench-Horizons.zip) into a new subdirectory called `study` in the extracted article kit. The following examples assume you are in the article kit with a `study` subdirectory. You can instead substitute its path. Use the numerical environment in the guide.

```sh
python -IB study/weights.py --panel N24 --scope triples --contract P --budget 98 --shares 3,1,1 --out flip.json
python -IB study/weights.py --panel N24 --scope triples --contract P --budget 98 --shares 1219,494,494 --out tie.json
python -IB study/weights.py --panel N24 --scope triples --contract P --budget 98 --floor 1/10 --out floor.json
```

The first query returns a negative worst gain. The second ties at exactly zero. The third fails to guarantee a 0.1 sfu saving at equal weights. These are sensitivity examples. Choose a meaningful threshold and lead mix before inspecting test outcomes for your own comparison.

## A separate CSV producer

```sh
python -IB participant_check.py study example --full
```

The script extracts a predictor-only input file and starts `submit.py` in another process. The example predicts the latest reading plus half the change since the corresponding earlier day. Without the earlier reading it uses the current one. It runs an existing fixed control through a public interface. The producer imports no benchmark modules and never opens outcomes. The evaluator rejects missing, duplicate, extra and one-second-late entries, then matches all 48 pooled and lead-specific minima to stored results across both recovery rules and six budgets. All scripts and comparisons were built within the project.

To try your own rule, copy `submit.py` to `my_model.py` and change `issue` there. Keep the original kit intact. Use `example/inputs.csv` as the schema. It contains the release day, lead in hours, deadline, current reading, earlier reading and earlier day if available. The example only exposes a history of one linked report, with one current bulletin per issue date. Both points in the prediction file are in integer half-sfu. For fitted models supply a record of earlier training inputs and cutoffs. A CSV timestamp alone cannot prove causality. Public outcomes rule out guaranteed blindness.

```sh
python -IBS my_model.py example/inputs.csv mine.csv
python -IBS study/examples/attach.py gains.csv --from-forecast mine.csv
python -IB study/weights.py --csv gains.csv --contract P --budget 100 --scale 2 --common 21,21,21 --out my_score.json
```

The first step emits 2,949 active predictions. The second joins to verification and supplies 3,003 dated positions across 1,001 exposed reports. The last includes 21 common verified backups per lead, for 1,004 scored predictions per lead. `center_worst` gives the answer under a single set of dates. Each member of `individual` can have its own minimizing dates. Their average is only a lower bound on the pooled minimum.

For the T contract keep only the first gain in each row, clear `history` and retain zero rows for the same exposure. `participant_check.py` shows this conversion. If another model changes training, the set of affected dates or the dependence on reports, supply an appropriate adapter and solver. Avoid treating this example as a universal stateful model interface.
