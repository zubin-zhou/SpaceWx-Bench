# Reproducing the historical proxy

Use Python 3.11 with NumPy 2.2.6. Run commands from the repository root.

1. Run `python wxbench.py coverage --solve` for the two-run event and utility bounds. Run `python analysis/warnings/stress.py --out ../stress.csv` for all run limits.
2. Run `python wxbench.py paper --resample` for the event grouping and forecast contrasts. Run `python wxbench.py tradeoff --out ../curve` for all 231 rules.
3. For fresh predictions, follow the [provider guide](../history/REBUILD.md). Run `python wxbench.py trial --source ../inputs --out ../proxy`, then `python analysis/decisions/notice.py --repo . --study ../proxy/study`. Run the [classifier control](../../docs/PROTOCOL.md) and [training supplement](../roster/README.md) on this same study.

The proxy pairs SWPC wind from ISWA with the provisional WDC Kyoto Dst column in OMNI2. The archive does not establish historical receipt. Keep downloaded measurements, feature matrices, probabilities and checkpoints local. The code uses Q as the proxy field, A for OMNI. P in these summary tables identifies the same provisional proxy. The 5% matched rule uses 127 distinct quiet validation targets per service. The separate joint ceiling permits different counts.

* [D2](d2.csv) reports ridge RMSE minus tree RMSE in nT. For each fixed predictor, compare all calls with the external background filter and the feed's own complete histories. The difference between their reductions is 0.599 nT. The two Dst channels agree, so only the wind changes. See [paired results](../controls/selection_rt_scores.csv).
* [Model curves](grid.csv), [matched and alternative thresholds](../decisions/thresholds.csv) and [annual comparisons](../decisions/contrasts.csv) use B for Bulletin and R for History. The retained Q prefix selects the SWPC feed. Read [the training protocol](../paper/README.md) for the CPU attention model.
* [Exact extremes](endpoints.csv) are per metric and year. Add like endpoints across years. A run cap of zero denotes unrestricted fragmentation. [Stability](stable.csv) uses paired date weights. [Simultaneous interruptions](limited/group_total.csv) apply fixed witnesses. Unserved storm calls count leads separately. The notice command counts targets losing both leads.
