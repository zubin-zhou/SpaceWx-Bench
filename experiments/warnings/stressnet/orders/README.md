# Does a larger search budget change the winner?

[Outage protocol](../README.md) · [Candidate losses](../results/validation.csv) · [Counts](results/counts.csv) · [Changes along each budget step](results/changes.csv) · [All menus](results/orders.csv)

This follow-up examines the order chosen for the primary experiment. It reuses the fitted models and the validation scores. Test data are used to describe sensitivity after selection. Do not choose a search order by these results.

## Reproduce

From the starter or repository root, use Python 3.11, NumPy 2.2.6 and an unused output directory.

~~~sh
python experiments/stressnet/orders/run_orders.py --out order-check
~~~

The script verifies the 63 matching primary settings, replays both endpoints of every distinct comparison and writes three CSVs. No fitting or compiler is needed.

## What is held fixed?

Choose one, two or three settings from each family. The classical side uses ridge and boosting. The neural side uses an MLP and a residual MLP with the same menu for seeds 17, 43 and 101. Each side therefore gets 2, 4 or 6 validation scores per seed. Compute costs can differ. Ties retain the original [selection order](../losses.py).

Each family can add its three settings in six orders. Varying the four orders independently gives **1,296 nested paths**. At budgets 2, 4 and 6 there are respectively 81, 81 and 1 distinct menus. Each menu uses the same three validation criteria and seven task-period panels. Across 3,423 settings, 404 distinct comparisons remain after reusing identical selected models within a panel.

All results use the common terminal forecast, at most 5% missing files and two runs in eligible order. A negative neural minus classical loss favors the neural side. In the table below, the two directions refer to the winner **without any added outages**.

| D5, 2026, budget 2 to 4 | Neural to classical | Classical to neural | Unchanged |
|---|---:|---:|---:|
| Full validation | 360 | 72 | 864 |
| Later half of validation dates | 204 | 204 | 888 |
| Worst validation loss | 144 | 336 | 816 |

On the primary path, only seed 101 moves from six to twelve epochs for this step under full validation. The average nominal winner changes in both years. D4 has a different pattern. The classical side starts ahead in every menu and period, but the ability to reverse that ranking under an outage depends on the menu. Shared predictions and dates make path counts dependent. They do not give probabilities of future wins.

## Read the tables

- **counts.csv** groups menus by task, period, criterion and budget. Compare `neural_ahead` without added losses and `can_flip` after searching for a shared list.
- **changes.csv** counts switches on nested paths. Its last two columns count changes in whether a reversal is possible.
- **orders.csv** records every unique menu per panel and criterion. Read the four family columns as strings to preserve leading zeros. The symbols 0, 1, 2 denote early, middle and last settings. The original sequence is 1, then 12, then 012. Use the zero-based endpoint indices with the roster in [masks.json](../results/masks.json). For nondefault menus use the script above. The parent replay command uses the primary menu only.
