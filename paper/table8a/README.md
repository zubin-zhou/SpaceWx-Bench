# False-alarm hours saved under shared bulletin loss

In [Section 5.4](../SpaceWx-Bench-KDD-2027-preview.pdf#page=7), the two-run row of Table 8A reports storm coverage and utility. This companion measures the hours saved by History relative to Bulletin on the same R1 Proxy calendar, with provisional Dst. Positive values mean fewer false alarms.

| Window | Files allowed to go missing | Minimum saved | Maximum saved |
|---|---:|---:|---:|
| 2025 test dates | 33 of 662 | 33 h | 144 h |
| 2026 test dates | 27 of 542 | 30 h | 120 h |
| Combined | Separate annual budgets | **63 h** | **264 h** |

Both services trigger 127 false alarms on validation. On intact test dates, Bulletin incurs 1,080 false-alarm hours and History incurs 897, a saving of 183 hours.

## Run offline

From the repository root with Python 3.11 and NumPy 2.2.6, run

```sh
python paper/table8a/verify.py
```

For a smaller download, save [verify.py](verify.py) and [endpoints.json](endpoints.json) together. Download the [Frozen ZIP](https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/5caf0ab2cb59b592a3cd5638f9dd05d48aafbc3b/kits/SpaceWx-Bench-Frozen.zip) and leave it compressed. Run these commands in that directory.

```sh
python -m pip install numpy==2.2.6
python verify.py SpaceWx-Bench-Frozen.zip
```

The script checks the ZIP digest and prints four annual endpoints followed by `Verified 63 to 264 false-alarm hours saved.` The JSON lists each missing file and the two services' false-alarm hours at each endpoint.

## Calculation

A lost file affects every forecast that uses it. Each year allows up to two contiguous runs and at most 5% of the files. The two annual budgets are independent, so the minima add and the maxima add.

The solver normally scores 48 times the change in storms warned minus the change in false-alarm hours. We omit storm terms before optimizing. This leaves Bulletin hours minus History hours. Subtracting the reported coverage and utility extrema could mix different outages. We replay each optimizing file list with both services and verify the file count, run count and resulting hours.
