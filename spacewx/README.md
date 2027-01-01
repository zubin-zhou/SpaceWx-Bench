# The Python package

Use [physical](../docs/PHYSICAL.md) for Sun-to-Earth IDs. The commands below use legacy IDs.

From the parent folder run `python -m spacewx list`. See the [CLI guide](../docs/START.md) for runnable examples. A full checkout and the extracted starter both include the following modules.

| Layer | Read first | Responsibility |
|---|---|---|
| Public interface | [API](__init__.py) · [CLI](__main__.py) | Entry points for Python and shell users |
| Forecast data | [Core](core.py) · [Orbit data](orbit.py) · [Practice](practice.py) | Calendar, data access, submission and evaluation |
| Development | [Splits](development.py) · [Selection](selection.py) · [Baselines](models.py) | Dated partitions, validation and forecast rules |
| Common outages | [CLI](paired/cli.py) · [Models](paired/models.py) · [Engine](paired/engine.py) | Compare alternatives under one shared release history |
| Fixed reference | [Stress example](robust.py) | Teaching example with a different fallback and comparison |
| Checks | [Core](selftest.py) · [Splits](test_splits.py) · [Paired](paired/test.py) | Regression tests invoked from the root |

Use [the training example](../experiments/support/examples/fit/README.md) to add a predictor without changing task data. The neural and shared-outage experiments are standalone scripts outside the installable API.
