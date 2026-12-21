# Which copy was eligible?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This forecast-only release links 4,243 source objects to the same target and decision calendar across two tasks. Use it to try a new archive rule, find a specific correction or trace where a score comes from. Start in the top-level directory. Use Python 3.11 with SQLite window functions. Each output path must be new.

```sh
python -IBS experiments/vintages/archive.py --build messages.sqlite
python -IBS experiments/vintages/archive.py --db messages.sqlite --slot 2025-05-31T12:30:00Z --minutes 5 --policy dual --out trace.csv
```

Open `trace.csv`. For the 2 June bin starting at midnight, the selected IEM file predicts 3⅓ Kp. An NCEI file indexed under the same 31 May slot predicts 7⅔. It bears a 15:35 printed time. A join on the nominal filename alone would move that forecast back to the 12:30 decision. See also the 11 November 2025 case, which changes both Kp and the R3+ probabilities. None of these clocks establishes the first receipt by a user.

## What the tables mean

| Table | Rows | Key or invariant |
|---|---:|---|
| `slots` | 2,740 | Twice daily at 00:30 and 12:30 UTC from 30 December 2022 through 29 September 2026 |
| `targets` | 12,321 | D4 bin or D5 day, inclusive start, exclusive end |
| `schedule` | 49,284 | Four nominal opportunities per task and target, including absent files |
| `messages` | 4,243 | Raw identity, printed and archive timestamps, eligible slot or null and extraction status |
| `cells` | 76,230 | One value per assigned message, task and in-panel target |

The source is [messages.csv](messages.csv), locked by [seal.json](seal.json) after the [paired extraction](protocol.md). File ID is the data row number starting at one. A forecast can cover two UTC dates following the scheduled date. In particular, each of the two slots of 30 December 2025 serves both evaluation periods. Count each file only once. In the wide CSV, `d1` and `d2` refer to these two dates. A `kpHH` value is three times Kp for the interval starting at HH UTC. An `r3` value is the percentage for a UTC day. Blanks indicate an unassigned object or a target outside the panel. The release omits present-day forecasts, prose, labels and user receipt times.

NCEI supplies 2,178 retained objects. We count 2,043 earliest valid IEM DAYTDF transmissions and 17 later ones. Four IEM messages conflict with matrix dates and one has an unresolved slot clock. All five keep their identifiers and status but can never supply a cell. Read the [slot rules](../../kp/wire_notes.md) for the assignment convention. The normalized signature comparisons in [lineage.md](lineage.md) and [sections.md](sections.md) are retrospective. They never affect eligibility.

## Querying a decision

Omit `--slot` for all 49,284 scheduled decisions. The optional time is the nominal decision, not the target time. `--minutes` accepts 0, 1, 5 and 60. The [SQL query](asof.sql) first filters by the clock and exact target. A retained object is eligible only if the nominal slot is no later than the requested slot and both timestamps are no later than the deadline. Then select the newest nominal slot and resolve copies.

| `--policy` | Within that slot |
|---|---|
| `ncei` | One retained NCEI file, requiring its HTTP modification time |
| `first` | Earliest eligible IEM transmission by WMO time |
| `latest` | Last eligible IEM transmission by WMO time |
| `dual` | Earliest eligible copy across both collections, IEM at a tie |

Both sources require the printed time. The archive clock fields measure different things. A delayed stamp can reflect an archive rewrite. No policy uses the fact that a later correction will arrive. The available object can supply multiple forecasts with the same issue clock. If none qualifies, `prediction` uses 2 Kp or probability 0.05. A blank `scaled` value denotes that fallback. The two tasks use Kp MAE and Brier score respectively.

## Replaying the comparisons

```sh
python -IBS experiments/vintages/study.py --out study --reference reference
python -IBS experiments/vintages/control.py study control.json
python -IBS experiments/vintages/ranges.py study study/ranges.csv
```

Set `reference` to the root containing `outputs`, or omit `--reference reference` to compute without comparison. The first command seals 16 complete decision streams in `before-labels.json` before loading any labels. It checks the ordered hashes and creates three tables. The independent Python control reconstructs every decision and checks legacy clocks, a future nominal slot posted early, a correction exactly on the deadline and the same correction a second later. It perturbs future cells and tests invalid inputs. The third command covers all common constant backups under the [exploratory design](ranges.md). With NumPy installed, run `python -IB experiments/vintages/check.py study audit.json` for independent numerical checks, including deletion, block sampling and the fallback range.

* `availability.csv` counts distinct files eligible at their own decision or at any decision, and those actually used at least once. A later IEM version can be eligible without changing the delivered number.
* `policies.csv` counts routes, sources and outcomes on each direct and complete sample. Alerts use numerical Kp ≥ 5 and probability ≥ 0.10. Missing scores mean zero support.
* `contrasts.csv` compares A minus B within each cycle. `paired_direct` requires current reports in both arms. Changes are from B to A. `changed_object` includes entering or leaving backup. `changed_archive` requires two actual objects. `changed_cycle` includes entering or leaving backup. `changed_same_cycle_value` counts changes of number with no change of nominal source. `low` and `high` are paired 28-day percentiles with at least two blocks changing and 95% nonempty draws. D5 `minimum` and `maximum` use one label per disputed day.
* `ranges.csv` partitions complete differences into backup replacements, changes of nominal source, changes of copy only and unchanged routes. Contributions divide by every scheduled target after the indicated year omission. `absent`, `issued_late` and `archive_late` count how far the second policy got toward a usable source on new coverage. `incoming_loss` is the first arm's **sum** on these replacements. `worse_left` and `worse_right` bound the interval of shared constants where A has strictly larger mean loss. The inclusion flags distinguish a domain endpoint from a tie. Empty limits mean there is no such interval. Alternative constants are 1 and 3 Kp or probabilities 0 and 0.10. These ranges concern a fixed historical sample. They are unsuitable for choosing a backup on test data.

[Sources and terms](../../../docs/UPDATE-SOURCES.md) · [Benchmark definitions](../../../docs/UPDATES.md) · [Forecast supply and scoring](../../support/reproduce/bulletins.py)
