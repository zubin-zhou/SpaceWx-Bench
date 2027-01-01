"""Kp, ap, Ap, sunspot number and F10.7 from GFZ Potsdam.

Source: https://kp.gfz-potsdam.de/app/files/Kp_ap_Ap_SN_F107_since_1932.txt
(redirects to kp.gfz.de; one file covers 1932-present, ASCII, blank
separated, missing values are -1 / -1.0).

Kp and ap are 3-hourly (8 values per UT day); Ap, sunspot number (SN) and
F10.7 are daily and are repeated across that day's 8 rows so the whole file
collapses to one tidy frame on a 3-hour grid.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ._http import default_raw_dir, download

URL = "https://kp.gfz-potsdam.de/app/files/Kp_ap_Ap_SN_F107_since_1932.txt"


def _parse_file(path: Path) -> pd.DataFrame:
    rows = []
    with open(path) as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            rows.append(line.split())

    cols = [
        "year", "month", "day", "days", "days_m", "bsr", "db",
        "kp1", "kp2", "kp3", "kp4", "kp5", "kp6", "kp7", "kp8",
        "ap1", "ap2", "ap3", "ap4", "ap5", "ap6", "ap7", "ap8",
        "ap_daily", "sn", "f107_obs", "f107_adj", "definitive",
    ]
    raw = pd.DataFrame(rows, columns=cols).astype(float)

    date = pd.to_datetime(
        {"year": raw["year"], "month": raw["month"], "day": raw["day"]}
    ).dt.tz_localize("UTC")

    records = []
    for i in range(8):
        ts = date + pd.to_timedelta(3 * i, unit="h")
        records.append(
            pd.DataFrame(
                {
                    "time": ts,
                    "kp": raw[f"kp{i + 1}"],
                    "ap": raw[f"ap{i + 1}"],
                    "ap_daily": raw["ap_daily"],
                    "sunspot_number": raw["sn"],
                    "f107_obs": raw["f107_obs"],
                    "f107_adj": raw["f107_adj"],
                    "definitive": raw["definitive"],
                }
            )
        )
    df = pd.concat(records).set_index("time").sort_index()

    for col in ["kp", "ap", "ap_daily", "sunspot_number", "f107_obs", "f107_adj"]:
        df.loc[np.isclose(df[col], -1.0), col] = np.nan

    return df


def load(
    start: str | pd.Timestamp,
    end: str | pd.Timestamp,
    data_root: Path | str = "data",
    force: bool = False,
) -> pd.DataFrame:
    """Load Kp/ap/Ap/SN/F10.7 for ``[start, end]`` on a 3-hour UTC grid."""
    start = pd.Timestamp(start, tz="UTC")
    end = pd.Timestamp(end, tz="UTC")
    raw_dir = default_raw_dir("kp_f107", data_root)
    dest = raw_dir / "Kp_ap_Ap_SN_F107_since_1932.txt"
    download(URL, dest, force=force)

    df = _parse_file(dest)
    return df[(df.index >= start) & (df.index <= end)]
