"""Build the 2010–2026 scalar archive and its replay clocks."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from alphasolar.data import kp_f107, omni
from alphasolar.data.builder import SplitConfig, build_dataset

ROOT = Path(__file__).resolve().parent / "formal-data"
START = pd.Timestamp("2010-01-01", tz="UTC")
END = pd.Timestamp("2026-10-18", tz="UTC")
OMNI_COLUMNS = ("plasma_speed", "proton_density", "bz_gsm", "field_mag_avg")
GFZ_FILE = "Kp_ap_Ap_SN_F107_since_1932.txt"
SOURCE_CLOCKS = {
    "omni": (1, 1, "Earth-shifted hourly interval start + 1h close + 1h replay margin"),
    "dst": (1, 1, "Hourly index interval start + 1h close + 1h replay margin"),
    "kp": (3, 1, "3h UT interval start + 3h close + 1h replay margin"),
    "f107": (0, 4, "20:00 UT nominal noon observation + 4h replay margin"),
}


def formal_sources(raw):
    annual = []
    for year in range(START.year, END.year + 1):
        path = raw / "omni" / f"omni2_{year}.dat"
        frame = omni._parse_file(path)
        expected = pd.date_range(f"{year}-01-01", f"{year + 1}-01-01", freq="h", tz="UTC", inclusive="left")
        if not frame.index.equals(expected):
            raise ValueError(f"Unexpected OMNI2 interval labels in {path}")
        annual.append(frame)
    solar_wind = pd.concat(annual).loc[START:END]
    gfz = kp_f107._parse_file(raw / "kp_f107" / GFZ_FILE)
    daily = gfz.loc[gfz.index.hour == 0, ["f107_adj"]].copy()
    daily.index = daily.index + pd.Timedelta(hours=20)
    return {
        "omni": solar_wind[list(OMNI_COLUMNS)],
        "dst": solar_wind[["dst"]],
        "kp": gfz.loc[START:END, ["kp"]],
        "f107": daily.loc[START:END],
    }, gfz


def attach_clocks(ds, sources):
    index = ds.indexes["time"].tz_convert("UTC").tz_localize(None)
    ds = ds.assign_coords(time=index)
    for source, frame in sources.items():
        close, margin, rule = SOURCE_CLOCKS[source]
        observed = (index + pd.Timedelta(hours=close)).to_numpy(dtype="datetime64[ns]")
        ready = (index + pd.Timedelta(hours=close + margin)).to_numpy(dtype="datetime64[ns]")
        for column in frame:
            name = f"{source}__{column}"
            valid = ds[f"{name}__mask"].to_numpy()
            ds[f"{name}__observed_time"] = ("time", np.where(valid, observed, np.datetime64("NaT", "ns")))
            ds[f"{name}__available_time"] = ("time", np.where(valid, ready, np.datetime64("NaT", "ns")))
            ds[f"{name}__observed_time"].attrs["definition"] = "End of observation interval (or F10.7 nominal 20 UTC epoch)"
            ds[f"{name}__available_time"].attrs.update(
                definition=rule,
                clock_type="retrospective_replay_proxy",
                nominal_ready_delay_hours=close + margin,
            )
    return ds


def main():
    sources, gfz = formal_sources(ROOT / "raw")
    split = SplitConfig(
        train_end=pd.Timestamp("2019-12-31", tz="UTC"),
        val_end=pd.Timestamp("2021-12-31", tz="UTC"),
        buffer=pd.Timedelta(days=27),
    )
    ds = attach_clocks(build_dataset(sources, split), sources)
    ds["split"] = ds["split"].astype("U8")
    dst_mark = np.full(ds.sizes["time"], "", dtype="U20")
    dst_mask = ds["dst__dst__mask"].to_numpy()
    index = ds.indexes["time"]
    dst_mark[(index < "2021-01-01") & dst_mask] = "final"
    dst_mark[(index >= "2021-01-01") & (index < "2026-10-01") & dst_mask] = "provisional"
    dst_mark[(index >= "2026-10-01") & dst_mask] = "quicklook"
    ds["dst__archive_quality"] = ("time", dst_mark)
    ds["dst__archive_quality"].attrs["scope"] = "OMNIWeb data-availability table at archive retrieval"
    kp_mark = gfz["definitive"].reindex(index.tz_localize("UTC")).to_numpy()
    kp_mask = ds["kp__kp__mask"].to_numpy()
    ds["kp__archive_definitive"] = ("time", np.where(kp_mask, kp_mark, np.nan))
    ds.attrs.update(
        time_tz="UTC",
        scalar_protocol="hourly interval/latency-gated archive replay",
        scalar_clocks=json.dumps(SOURCE_CLOCKS),
        source_omni="NASA CDAWeb OMNI2 near-Earth retrospective solar-wind hourly ASCII archive",
        source_dst="Kyoto Dst via NASA CDAWeb OMNI2, documented Dst archive quality per row",
        source_kp_f107="GFZ Kp/ap/Ap/SN/F10.7 historical archive (Kp 3h and adjusted F10.7 daily)",
        archive_limit=("Availability is interval close plus a replay margin, not historical issue/vintage data. "
                       "OMNI2 mixes retrospectively corrected/reprocessed data, some IMF time shifts use later "
                       "plasma readings, and archived Kp/Dst may differ from the initial nowcast."),
    )
    out = ROOT / "processed" / "paper_split" / "dataset.zarr"
    out.parent.mkdir(parents=True, exist_ok=True)
    ds.to_zarr(out, mode="w", zarr_format=2, consolidated=True)
    stored = xr.open_zarr(out, chunks=None)
    counts = {}
    for source, frame in sources.items():
        for column in frame:
            name = f"{source}__{column}"
            values, mask = stored[name].to_numpy(), stored[f"{name}__mask"].to_numpy()
            observed = stored[f"{name}__observed_time"].to_numpy()
            ready = stored[f"{name}__available_time"].to_numpy()
            assert np.array_equal(np.isfinite(values), mask)
            assert np.array_equal(~np.isnat(observed), mask) and np.array_equal(~np.isnat(ready), mask)
            assert (ready[mask] >= observed[mask]).all()
            counts[name] = int(mask.sum())
    assert np.all(stored.indexes["time"].hour[stored["f107__f107_adj__mask"].to_numpy()] == 20)
    assert np.all(stored.indexes["time"].hour[stored["kp__kp__mask"].to_numpy()] % 3 == 0)
    report = {
        "rows": stored.sizes["time"],
        "first": str(stored.indexes["time"][0]),
        "last": str(stored.indexes["time"][-1]),
        "splits": pd.Series(stored["split"].to_numpy()).value_counts().to_dict(),
        "valid_rows": counts,
        "dst_quality": pd.Series(dst_mark[dst_mask]).value_counts().to_dict(),
        "checksum": stored.attrs["checksum"],
        "raw_sources": {
            "omni_manifest": "raw/omni/provenance.json",
            "dst_status": "Direct WDC Kyoto TLS connection failed; Dst is the Kyoto series distributed in OMNI2.",
            "gfz_file": f"raw/kp_f107/{GFZ_FILE}",
            "gfz_origin": "https://kp.gfz-potsdam.de/app/files/Kp_ap_Ap_SN_F107_since_1932.txt",
            "gfz_sha256": hashlib.sha256((ROOT / "raw" / "kp_f107" / GFZ_FILE).read_bytes()).hexdigest(),
        },
        "clock_rules": SOURCE_CLOCKS,
        "limitation": stored.attrs["archive_limit"],
    }
    (out.parent / "scalar_manifest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
