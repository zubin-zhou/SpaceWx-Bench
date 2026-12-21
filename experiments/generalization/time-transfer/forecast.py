"""Apply the fixed +24 h rules to a feature window. Never use the verifying bin here."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median
from datetime import datetime, timezone
import numpy as np
from data import (LOCK, PROTOCOL, PANELS, arcs_for, design, hashfile, hour, make_calendar,
                  raw, read, require, save, trajectory, write)

SOURCE = {"solo": "psp", "psp": "solo", "solo_later": "psp", "pvo": "h2"}


def stream(cache, panel):
    """Recover eligible hourly values from locked files. Missing hours stay absent."""
    if panel == "pvo":
        roles = [("pvo_"+str(y), y) for y in range(1987, 1992)]
    elif panel == "solo_later":
        roles = [(panel, 2026)]
    else:
        roles = [(panel+"_annual_"+str(y), y) for y in range(2018 if panel == "psp" else 2020, 2026)]
    if panel != "pvo":
        times, r = trajectory(cache, panel)
    values = {}
    report = {}
    for role, year in roles:
        lines = raw(cache, role).splitlines()
        base = hour(f"{year}-01-01T00:00:00Z")
        keys = []
        good = []
        position = []
        for i, line in enumerate(lines):
            y, d, h = int(line[:4]), int(line[4:8]), int(line[8:11])
            t = base + (d-1)*24+h
            require(y == year and 0 <= h < 24 and 1 <= d <= 366, "Invalid UTC fields")
            if panel == "pvo":
                require(t == base+i and len(line) == 141, "Invalid PVO time index")
                fields = line.split()
                require(len(fields) == 21, "PVO schema")
                km, lat, lon = map(float, fields[16:19])
                radius = float(fields[6])
                if radius != 9999.99:
                    require(.32 <= radius < .80, "PVO outside corridor")
                position.append(radius)
                speed = km * math.cos(math.radians(lat)) * math.cos(math.radians(lon))
                if not (0 < km < 9999.9 and abs(lat) <= 90 and abs(lon) <= 180):
                    continue
            else:
                require(len(line) == 134, "Unexpected COHO format")
                # Widths 4,4,3,7,7,7,9,9,9,9,8,8,8,8,8,8,8,10.
                speed, density = float(line[68:76]), float(line[116:124])
                radius = float(line[11:18])
                position.append(radius)
                if not .01 <= density <= 9500:
                    continue
            if 125 <= speed <= 1000:
                keys.append(t)
                good.append(speed)
        if panel == "pvo":
            require(len(lines) == hour(f"{year+1}-01-01T00:00:00Z")-base, "PVO annual length")
            keep = [True]*len(keys)
        else:
            hrs = [base + (int(v[4:8])-1)*24+int(v[8:11]) for v in lines]
            require(hrs == sorted(set(hrs)), "Repeated or unordered COHO keys")
            if panel == "solo_later":
                require(hrs == list(range(base, hour("2026-08-01T00:00:00Z"))), "Truncated interval")
            all_r = np.interp(np.asarray(hrs)+.5, times, r, left=np.nan, right=np.nan)
            observed = np.asarray(position)
            ok = np.isfinite(all_r) & (observed >= .03) & (observed <= 1.15)
            if ok.any():
                require(np.mean(abs(observed[ok]-all_r[ok]) > .015) <= .005, "COHO/JPL mismatch")
            rmid = np.interp(np.asarray(keys)+.5, times, r, left=np.nan, right=np.nan)
            keep = (rmid > .04) & (rmid <= 1.05)
        require(len(set(keys)) == len(keys), "Duplicate source key")
        values.update({t:v for t,v,k in zip(keys, good, keep) if k})
        report[role] = dict(hours=len(lines), accepted=int(sum(keep)))
        if panel == "pvo":
            report[role].update(missing_position=sum(r == 9999.99 for r in position))
    return values, report


def model(x, fit):
    return fit["intercept"] + (x-fit["mean"])/fit["scale"]*fit["slope"]


def predict(window, fit, secondary=None):
    """window[0] is the hour beginning at t-2. Missing bins are None."""
    require(len(window) == 24, "Need exactly 24 hourly slots")
    recent = [x for x in window[:12] if x is not None]
    n6, n24 = (sum(x is not None for x in window[:j]) for j in (6, 24))
    last = window[0]
    state = "absent" if last is None else ("strict" if n6 >= 4 and n24 >= 18 else "sparse")
    ar = None if last is None else model(last, fit)
    alt = None if last is None or secondary is None else model(last, secondary)
    return dict(state=state, n6=n6, n12=len(recent), n24=n24,
                strict=ar if state == "strict" else None, relaxed=ar,
                median=median(recent) if len(recent) >= 9 else None,
                h1_strict=alt if state == "strict" else None, h1_relaxed=alt,
                constant=400., last=last if last is not None else 400.)


def issue_one(values, t, fit, secondary=None):
    """Only request the 24 bins whose ends are at least one hour old."""
    return predict(tuple(values.get(t-lag) for lag in range(2,26)), fit, secondary)


def issue(cache, out):
    cfg = design()
    original = json.loads((out / "calendars.json").read_bytes())
    require(original["lock"] == LOCK and original["protocol"] == PROTOCOL, "Changed design")
    info = dict(calendars_sha256=hashfile(out / "calendars.json"), files={}, counts={}, input_quality={})
    for panel in PANELS:
        path = out / (panel+"-calendar.csv")
        require(hashfile(path) == original["files"][path.name], "Changed issue list")
        calendar = read(path)
        require(calendar == make_calendar(cache, panel), "Calendar disagrees with historical positions")
        values, quality = stream(cache, panel)
        info["input_quality"][panel] = quality
        fit = cfg["models"][SOURCE[panel]]
        sensitivity = cfg["models"]["h1"] if panel == "pvo" else None
        records = []
        for row in calendar:
            t = hour(row["issue_utc"])
            records.append({**row, **issue_one(values, t, fit, sensitivity)})
        dest = out / (panel+"-issuance-local.csv")
        write(dest, records)
        info["files"][dest.name] = hashfile(dest)
        info["counts"][panel] = dict(Counter(r["state"] for r in records))
    info["generated_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    save(out / "forecast-seal.json", info)
    print("Sealed all four panels. Issuance contents include local fallback observations.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    issue(args.cache, args.out)
