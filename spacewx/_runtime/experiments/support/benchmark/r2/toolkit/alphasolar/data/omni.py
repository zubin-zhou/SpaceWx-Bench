"""OMNI2 hourly solar-wind / IMF / geomagnetic data (NASA SPDF).

Source: https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/omni2_YYYY.dat

Format reference: https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/omni2.text
Each line is whitespace-separated, one record per hour, 55 fixed fields.
Fill values (e.g. 999.9, 9999999.) mark missing data and are converted to NaN.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ._http import default_raw_dir, download

BASE_URL = "https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/omni2_{year}.dat"

# (column name, fill value or None if the field has no documented fill / is never missing)
COLUMNS: list[tuple[str, float | None]] = [
    ("year", None),
    ("doy", None),
    ("hour", None),
    ("bartels_rotation", 9999),
    ("imf_spacecraft_id", 99),
    ("sw_spacecraft_id", 99),
    ("imf_points", 999),
    ("plasma_points", 999),
    ("field_mag_avg", 999.9),
    ("mag_avg_field_vector", 999.9),
    ("lat_angle_avg_field", 999.9),
    ("lon_angle_avg_field", 999.9),
    ("bx_gse_gsm", 999.9),
    ("by_gse", 999.9),
    ("bz_gse", 999.9),
    ("by_gsm", 999.9),
    ("bz_gsm", 999.9),
    ("sigma_b_mag", 999.9),
    ("sigma_b", 999.9),
    ("sigma_bx", 999.9),
    ("sigma_by", 999.9),
    ("sigma_bz", 999.9),
    ("proton_temp", 9999999.0),
    ("proton_density", 999.9),
    ("plasma_speed", 9999.0),
    ("plasma_flow_lon", 999.9),
    ("plasma_flow_lat", 999.9),
    ("na_np_ratio", 9.999),
    ("flow_pressure", 99.99),
    ("sigma_t", 9999999.0),
    ("sigma_n", 999.9),
    ("sigma_v", 9999.0),
    ("sigma_phi_v", 999.9),
    ("sigma_theta_v", 999.9),
    ("sigma_na_np", 9.999),
    ("electric_field", 999.99),
    ("plasma_beta", 999.99),
    ("alfven_mach", 999.9),
    ("kp", None),
    ("sunspot_number", 999),
    ("dst", 99999),
    ("ae", 9999),
    ("proton_flux_gt1", 999999.99),
    ("proton_flux_gt2", 99999.99),
    ("proton_flux_gt4", 99999.99),
    ("proton_flux_gt10", 99999.99),
    ("proton_flux_gt30", 99999.99),
    ("proton_flux_gt60", 99999.99),
    ("flag", None),
    ("ap_index", 999),
    ("f107_index", 999.9),
    ("pcn_index", 999.9),
    ("al_index", 99999),
    ("au_index", 99999),
    ("magnetosonic_mach", 99.9),
]

_FILL_TOL = 1e-3


def _parse_file(path: Path) -> pd.DataFrame:
    names = [c for c, _ in COLUMNS]
    df = pd.read_csv(path, sep=r"\s+", header=None, names=names)

    timestamp = (
        pd.to_datetime(df["year"].astype(str), format="%Y")
        + pd.to_timedelta(df["doy"] - 1, unit="D")
        + pd.to_timedelta(df["hour"], unit="h")
    )
    df.index = pd.DatetimeIndex(timestamp, name="time").tz_localize("UTC")
    df = df.drop(columns=["year", "doy", "hour"])

    for name, fill in COLUMNS:
        if fill is None or name not in df.columns:
            continue
        is_fill = np.isclose(df[name].to_numpy(dtype=float), float(fill), atol=_FILL_TOL)
        df.loc[is_fill, name] = np.nan

    return df


def load(
    start: str | pd.Timestamp,
    end: str | pd.Timestamp,
    data_root: Path | str = "data",
    force: bool = False,
) -> pd.DataFrame:
    """Load OMNI2 hourly data for ``[start, end]``, downloading per-year files as needed."""
    start = pd.Timestamp(start, tz="UTC")
    end = pd.Timestamp(end, tz="UTC")
    raw_dir = default_raw_dir("omni", data_root)

    frames = []
    for year in range(start.year, end.year + 1):
        dest = raw_dir / f"omni2_{year}.dat"
        url = BASE_URL.format(year=year)
        download(url, dest, force=force)
        frames.append(_parse_file(dest))

    df = pd.concat(frames).sort_index()
    df = df[(df.index >= start) & (df.index <= end)]
    return df[~df.index.duplicated(keep="first")]
