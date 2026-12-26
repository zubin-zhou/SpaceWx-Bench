# Check the forecasts and their warnings

See the [V12 guide](../../docs/FROZEN.md) for the frozen panels, storm replay, images and expected results.

~~~sh
python wxbench.py paper
python wxbench.py link --out ../ridge
python wxbench.py paper --resample --out ../results
python wxbench.py coverage --solve
~~~

The first command uses the Python standard library. Install NumPy 2.2.6 for the other commands. The OMNI example and Proxy replay use different inputs. Saved study-specific files under data include annual-update controls. Use analysis/frozen and the standalone Frozen kit for the main estimates.
