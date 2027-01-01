# Contribute a check, model or correction

Start with the [model adapter](../examples/physical.py) and the [evaluation guide](../docs/PHYSICAL.md). Include the commit, task and fold, command, expected result and observed result in a reproduction report. Include your OS and dependency versions. Keep private paths, restricted data and row-level predictions in your local environment.

For a model contribution, provide a runnable adapter and describe when each input is available, how missing values are handled and how validation selects the model. Report scores and coverage on the same calendar. Include both directions for D4.

Run the following from the repository root with CPython 3.11 and NumPy 2.2.6. Use fresh output directories.

~~~sh
python -m unittest discover -s tests -v
python -m spacewx reproduce all --out results
python -m spacewx reproduce warnings --full --out extended
python tests/verify_results.py results extended
~~~

For changes to local-source preparation, rerun the relevant tasks with matching source hashes. Keep the [source credits and data terms](../SOURCES.md) with any redistributed assets.
