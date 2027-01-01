"""Unified, time-aligned dataset builder.

Takes the tidy per-source DataFrames produced by :mod:`alphasolar.data.omni`,
:mod:`alphasolar.data.kp_f107`, :mod:`alphasolar.data.dst`, and
:mod:`alphasolar.data.goes_xrs`, resamples everything to the 1-hour base
cadence described in the design doc (mean within the hour, NaN if no
samples -- never interpolated), builds per-variable and per-source
availability masks, assigns a train/val/test split with configurable
boundaries and buffer windows (27 days by default, to prevent recurrent
solar-wind structures from leaking across a split boundary), computes
normalization statistics on the train split only, and writes the result to
Zarr under ``data/processed/``.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

MASK_SUFFIX = "__mask"
AVAILABLE_PREFIX = "available__"


@dataclass
class SplitConfig:
    """Train/val/test boundaries, in absolute timestamps or as fractions of the data span.

    If ``train_end``/``val_end`` are given they take precedence; otherwise
    they are derived from ``train_frac``/``val_frac`` of the full time
    range. ``buffer`` is subtracted/added around each boundary; timestamps
    inside a buffer window are labeled ``"buffer"`` and excluded from all
    three splits. The spec default is 27 days (~1 Carrington rotation); the
    smoke test uses a much shorter buffer since its time window is short.
    """

    train_end: pd.Timestamp | None = None
    val_end: pd.Timestamp | None = None
    train_frac: float = 0.6
    val_frac: float = 0.2
    buffer: pd.Timedelta = field(default_factory=lambda: pd.Timedelta(days=27))


def _resample_1h(df: pd.DataFrame) -> pd.DataFrame:
    """Resample a tidy source frame to the 1h base cadence (mean, NaN if empty)."""
    out = df.resample("1h").mean()
    out.index.name = "time"
    return out


def resolve_split_boundaries(
    index: pd.DatetimeIndex, cfg: SplitConfig
) -> tuple[pd.Timestamp, pd.Timestamp]:
    if cfg.train_end is not None and cfg.val_end is not None:
        return cfg.train_end, cfg.val_end
    t0, t1 = index.min(), index.max()
    span = t1 - t0
    train_end = t0 + span * cfg.train_frac
    val_end = t0 + span * (cfg.train_frac + cfg.val_frac)
    return train_end, val_end


def assign_split(index: pd.DatetimeIndex, cfg: SplitConfig) -> np.ndarray:
    """Return an array of {"train","val","test","buffer"} labels, one per timestamp."""
    train_end, val_end = resolve_split_boundaries(index, cfg)
    buffer = cfg.buffer
    labels = np.full(len(index), "buffer", dtype=object)
    labels[index <= (train_end - buffer)] = "train"
    labels[(index > (train_end + buffer)) & (index <= (val_end - buffer))] = "val"
    labels[index > (val_end + buffer)] = "test"
    return labels.astype(str)


def _checksum(data: dict[str, np.ndarray]) -> str:
    h = hashlib.sha256()
    for name in sorted(data):
        h.update(name.encode())
        arr = np.nan_to_num(data[name], nan=-999999.0)
        h.update(arr.tobytes())
    return h.hexdigest()[:16]


def build_dataset(
    sources: dict[str, pd.DataFrame],
    split: SplitConfig | None = None,
) -> xr.Dataset:
    """Align ``sources`` (name -> tidy UTC-indexed DataFrame) onto a shared 1h grid.

    Returns an ``xr.Dataset`` with, for every ``source.variable``:
      - a float data variable (NaN where missing)
      - a boolean ``..._mask`` variable (True where observed)
    plus one boolean ``available__<source>`` variable per source (True if
    any of that source's variables are observed that hour), a ``split``
    string variable, and ``norm_mean__*`` / ``norm_std__*`` attrs computed
    on the train split only.
    """
    split = split or SplitConfig()

    resampled = {name: _resample_1h(df) for name, df in sources.items()}
    t_min = min(df.index.min() for df in resampled.values())
    t_max = max(df.index.max() for df in resampled.values())
    full_index = pd.date_range(t_min, t_max, freq="1h", tz="UTC", name="time")

    data_vars: dict[str, xr.Variable] = {}
    availability: dict[str, np.ndarray] = {}

    for source, df in resampled.items():
        df = df.reindex(full_index)
        any_available = np.zeros(len(full_index), dtype=bool)
        for col in df.columns:
            values = df[col].to_numpy(dtype=float)
            mask = ~np.isnan(values)
            any_available |= mask
            var_name = f"{source}__{col}"
            data_vars[var_name] = ("time", values)
            data_vars[var_name + MASK_SUFFIX] = ("time", mask)
        availability[AVAILABLE_PREFIX + source] = any_available

    for name, arr in availability.items():
        data_vars[name] = ("time", arr)

    split_labels = assign_split(full_index, split)
    data_vars["split"] = ("time", split_labels)

    ds = xr.Dataset(data_vars, coords={"time": full_index})

    train_mask = split_labels == "train"
    norm_stats = {}
    for name in list(ds.data_vars):
        if name.endswith(MASK_SUFFIX) or name == "split" or name.startswith(AVAILABLE_PREFIX):
            continue
        values = ds[name].to_numpy()[train_mask]
        valid = values[~np.isnan(values)]
        if valid.size > 0:
            norm_stats[name] = {"mean": float(valid.mean()), "std": float(valid.std() + 1e-8)}
        else:
            norm_stats[name] = {"mean": 0.0, "std": 1.0}

    train_end, val_end = resolve_split_boundaries(full_index, split)
    ds.attrs["split_train_end"] = str(train_end)
    ds.attrs["split_val_end"] = str(val_end)
    ds.attrs["split_buffer_hours"] = split.buffer / pd.Timedelta(hours=1)
    ds.attrs["norm_stats"] = json.dumps(norm_stats)
    ds.attrs["sources"] = json.dumps(sorted(sources))
    ds.attrs["time_start"] = str(t_min)
    ds.attrs["time_end"] = str(t_max)

    checksum_input = {
        name: ds[name].to_numpy()
        for name in ds.data_vars
        if not name.endswith(MASK_SUFFIX) and name != "split"
    }
    ds.attrs["checksum"] = _checksum(checksum_input)
    ds.attrs["version"] = f"{len(ds.data_vars)}vars_{len(full_index)}h_{ds.attrs['checksum']}"

    return ds


def save_dataset(ds: xr.Dataset, out_dir: Path | str) -> Path:
    """Write ``ds`` to Zarr under ``out_dir`` (falls back to Parquet if Zarr fails)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zarr_path = out_dir / "dataset.zarr"
    try:
        # Split labels are python strings/objects; xarray/zarr need a fixed dtype.
        # Timestamps are stored tz-naive (all times are UTC by construction;
        # zarr/netCDF time encoding does not support tz-aware datetime64).
        to_write = ds.copy()
        to_write["split"] = to_write["split"].astype("U8")
        naive_time = to_write.indexes["time"].tz_convert("UTC").tz_localize(None)
        to_write = to_write.assign_coords(time=naive_time)
        to_write.attrs["time_tz"] = "UTC"
        to_write.to_zarr(zarr_path, mode="w")
        return zarr_path
    except Exception:
        parquet_path = out_dir / "dataset.parquet"
        ds.to_dataframe().to_parquet(parquet_path)
        (out_dir / "dataset_attrs.json").write_text(json.dumps(ds.attrs))
        return parquet_path


def load_dataset(path: Path | str) -> xr.Dataset:
    path = Path(path)
    if path.suffix == ".zarr" or (path / ".zgroup").exists():
        ds = xr.open_zarr(path)
        if ds.attrs.get("time_tz") == "UTC":
            ds = ds.assign_coords(time=ds.indexes["time"].tz_localize("UTC"))
        return ds
    raise ValueError(f"Unsupported dataset path: {path}")
