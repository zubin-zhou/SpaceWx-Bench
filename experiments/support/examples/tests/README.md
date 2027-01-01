# Checks from the project root

In the standalone starter, run the same check as **python tests/check_starter.py**.

Use CPython 3.11 and NumPy 2.2.6. Start with the layout and offline D5 example. The check reads the local files and writes forecasts in a temporary directory.

~~~sh
python experiments/support/examples/tests/check_starter.py
~~~

Choose a deeper check by what changed. The following run in the starter and full repository.

| Area | Command |
|---|---|
| API and scoring | `python -m spacewx.selftest` |
| Development splits | `python -m spacewx.test_splits` |
| Task protocols, paired comparison | `python -m spacewx.paired.test` |
| Neural scores and weights | `python experiments/neural/check.py` |
| Outage endpoints and joint counts | `python experiments/stressnet/check.py` |
| Candidate orders | `python experiments/stressnet/orders/run_orders.py --out order-check` |

Use a fresh directory for the last command and compare its three tables with [the published results](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/stressnet/orders/README.md). For changes involving original observations follow the [contribution guide](../../../../.github/CONTRIBUTING.md).
