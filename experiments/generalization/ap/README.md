# Next-day Ap forecasts

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

These checks compare Australia's Space Weather Forecasting Centre (ASWFC) and NOAA using the same GFZ definitive planetary Ap observations. They use published error tables, matched forecast fields and block sums. They do not redownload bulletins or reconstruct the arrival time at either center.

After the [CPU replay](../../support/reproduce/VERIFY.md), run the [scores section](../../support/reproduce/STUDIES.md) to verify both analyses. To run the scripts separately, use the two directories from the same [materials revision](../../support/companions) and Python 3.11 with NumPy 2.2.6.

```sh
python -B experiments/ap/availability.py --study PATH/companions/coverage-followup/ap --out ap-coverage.json
python -B experiments/ap/products.py --study PATH/companions/verification-followup/ap --out ap-products.json
```

* `availability.py` verifies both cutoffs, the storm subset and equal-count masks. At 23:45 UTC, only 4,019 of 4,674 eligible dates have both forecasts. The ASWFC minus NOAA RMSE difference changes from −0.687 on unequal dates to −0.203 Ap on common dates.
* `products.py` verifies the product match and the sensitivity of the estimates to the choice of NOAA bulletin. First, substituting just two disputed November 2016 values from `daypre` for RSGA changes the paired midnight difference from −0.365 to −0.254 Ap on 4,664 dates. The second 95% interval includes zero.
* A broader overlap scan found 2,397 eligible midnight dates. The two NOAA products differ on the first-day value on 121 dates. On the 2,387 dates also served by ASWFC, the gap changes from −0.403 to −0.111 Ap. With NOAA filling the ten missing ASWFC forecasts, the full-schedule gap changes from −0.402 to −0.111. These product comparisons cannot determine which bulletin users received.

The archived study documents archive omissions, uncertainty intervals and the source products. The two cutoffs have different eligibility rules. Do not pool them.
