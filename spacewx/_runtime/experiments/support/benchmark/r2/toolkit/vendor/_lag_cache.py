"""Shared, per-(target, cadence) cached lag-feature frame.

`alphasolar.tasks.geomag_forecast.build_lagged_frame(ds, cfg, lead)` rebuilds
its *feature* columns (`cfg.history_hours` lags of each of `cfg.feature_vars`)
identically for every `lead` in `cfg.lead_hours` -- only the `y` column
(`df[cfg.target].shift(-lead)`) actually depends on `lead`. The probe scripts
call it once per lead inside a lead loop, so for Dst (4 leads) that lag
matrix -- the expensive part, a `history_hours * len(feature_vars)`-column
shift over the full multi-year hourly series -- gets rebuilt 4 times. This
module builds it once per `(target, cadence_hours)` and reuses it.
"""

from __future__ import annotations

from math import ceil

import numpy as np
import pandas as pd
import xarray as xr

from alphasolar.baselines.linear import RidgeBaseline
from alphasolar.tasks.geomag_forecast import ForecastTaskConfig


def base_lag_frame(ds: xr.Dataset, cfg: ForecastTaskConfig, *, shift_steps: int = 1) -> tuple[pd.DataFrame, list[str]]:
    """Returns ``(frame, lag_cols)`` with lag feature columns + ``hour_of_day`` + ``split``
    + the raw (unshifted) target column, built once (lead-independent).

    Archives carrying replay clocks start each predictor at its newest
    scheduled ready slot on the target cadence and filter individual late
    values. For older datasets without clocks, preserve origin-bin features.
    """
    cols = cfg.all_feature_cols()
    df = ds[list(cols) + ["split"]].to_dataframe()
    origins = df.index.to_numpy(dtype="datetime64[ns]")
    is_clocked = any(f"{col}__available_time" in ds for col in cols)
    lagged = {}
    for col in cols:
        clock = f"{col}__available_time"
        first_step = shift_steps if is_clocked else 0
        values = df[col]
        ready = None
        if clock in ds:
            first_step = max(shift_steps, ceil(ds[clock].attrs.get("nominal_ready_delay_hours", 0) / cfg.cadence_hours))
            ready = pd.Series(ds[clock].to_numpy(), index=df.index)
            values = values.where(ds[f"{col}__mask"].to_numpy() & np.isfinite(values))
        for lag in range(cfg.history_hours):
            hours = (first_step + lag) * cfg.cadence_hours
            feature = values.shift(hours)
            if ready is not None:
                feature = feature.where(ready.shift(hours).to_numpy(dtype="datetime64[ns]") <= origins)
            lagged[f"{col}_lag{lag}"] = feature
    out = pd.DataFrame(lagged, index=df.index)
    lag_cols = list(lagged.keys())
    out["hour_of_day"] = df.index.get_level_values("time").hour
    out["split"] = df["split"]
    out["_raw_target"] = df[cfg.target]
    return out, lag_cols


def frame_for_lead(base: pd.DataFrame, lead: int) -> pd.DataFrame:
    """Add the lead-specific ``y`` column and drop any row with a missing lag/target."""
    out = base.copy()
    out["y"] = out["_raw_target"].shift(-lead)
    return out.drop(columns=["_raw_target"]).dropna()


def strict_lag_ridge(ds: xr.Dataset, target: str, cadence_hours: int, lead: int, fit_rows: np.ndarray, shift_steps: int = 1):
    """Lag-ridge prediction at *every* row of ``ds``, for use as a residual model's base.

    `base_lag_frame`'s lag 0 is the row at the origin itself, whose value is measured after
    t0 (an hourly row covers ``[t, t+1h)``, a Kp row ``[t, t+3h)``). ``shift_steps=1`` moves
    every lag back one ``cadence_hours`` step so all inputs are strictly before t0;
    ``shift_steps=0`` is the inherited feature set when the dataset has no
    replay clocks. Clocked input also enforces each predictor's replay delay.
    The ridge recipe is `evaluate_hybrid`'s
    and it is fit on ``fit_rows`` only. Returns ``(pred, complete)``: rows with a missing lag
    (``complete`` False) are predicted with that lag at its train mean.
    """
    from probe_geomag import target_values

    cfg = ForecastTaskConfig(target=target, cadence_hours=cadence_hours)
    frame, lag_cols = base_lag_frame(ds, cfg, shift_steps=shift_steps)
    if not any(f"{col}__available_time" in ds for col in cfg.all_feature_cols()):
        frame[lag_cols] = frame[lag_cols].shift(shift_steps * cadence_hours)
    X = frame[lag_cols].to_numpy(dtype=np.float32)
    complete = ~np.isnan(X).any(axis=1)
    y, valid_y = target_values(ds, fit_rows, target, lead)
    keep = valid_y & complete[fit_rows]
    model = RidgeBaseline(alpha=1.0).fit(X[fit_rows[keep]], y[keep])
    return model.model.predict(np.nan_to_num(model.scaler.transform(X))), complete
