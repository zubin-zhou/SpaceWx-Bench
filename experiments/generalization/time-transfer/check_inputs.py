"""Audit the issue grid and lagged information with a second reader.

Use calendar text rather than Julian dates, direct sampling of neighboring radii,
simple local maxima and fixed-width PVO / split-field modern readers.
"""
from datetime import datetime, timedelta
import math
import numpy as np

from data import design, raw, require, read
from forecast import issue_one

EPOCH = datetime(1970, 1, 1)
HOUR = timedelta(hours=1)
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def utc(s):
    return (datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")-EPOCH)//HOUR


def date(t):
    return EPOCH + t * HOUR


def geometry(cache, panel):
    if panel == "pvo":
        return {}, [(utc("1987-01-01T00:00:00Z"), utc("1992-01-01T00:00:00Z"), None)]
    import json
    v = json.loads(raw(cache, panel + "_orbits"))["result"]
    points = {}
    for line in v.partition("$$SOE")[2].partition("$$EOE")[0].strip().splitlines():
        x = line.split(",")
        _, day, clock = x[1].split()
        y, m, d = day.split("-")
        # In this epoch the TDB printed minute is 01 and seconds are near 09.
        require(clock[3:8] == "01:09", "Unrecognized vector clock")
        t = (datetime(int(y), MONTHS.index(m)+1, int(d), int(clock[:2]))-EPOCH)//HOUR
        points[t] = math.hypot(*map(float, x[2:5])) / 149597870.7
    require(list(points) == list(range(min(points), max(points)+1, 6)), "Position grid")
    peaks = [t for t in list(points)[1:-1] if points[t-6] < points[t] > points[t+6]
             and date(t).year >= 2023]
    arcs = []
    if panel == "solo_later":
        require(peaks[:2] == [utc("2025-12-09T12:00:00Z"), utc("2026-05-27T00:00:00Z")],
                "Unexpected 2026 arc")
        peaks = peaks[:2]
    for a, b in zip(peaks, peaks[1:]):
        minimum = min(range(a, b, 6), key=points.get)
        tag = panel.split("_")[0]+"_"+date(minimum).strftime("%Y%m%d")
        if panel == "solo_later":
            a = utc("2026-01-01T00:00:00Z")
        arcs.append((a,b,tag))
    return points, arcs


def radius(t, points):
    a = int(t//6)*6
    if a not in points or a+6 not in points:
        return math.nan
    return (points[a]*(a+6-t)+points[a+6]*(t-a))/6


def grid(points, arcs):
    for a, b, label in arcs:
        for t in range(a+25, b-24):
            if not points or .32 <= radius(t-1.5, points) < .80:
                yield t, label or str(date(t).year)


def measurements(cache, panel, points):
    cfg = design()
    values = {}
    quality = dict(hours=0)
    distances, dv, non_fill = [], [], 0
    for role in cfg["inputs"]:
        if panel == "pvo":
            use = role.startswith("pvo_") and role[-4:].isdigit()
        elif panel == "solo_later":
            use = role == panel
        else:
            use = role.startswith(panel + "_annual_")
        if not use:
            continue
        previous = None
        for line in raw(cache, role).splitlines():
            quality["hours"] += 1
            f = line.split()
            y, d, h = map(int, f[:3])
            t = (datetime(y,1,1)-EPOCH)//HOUR + 24*(d-1)+h
            require(previous is None or previous+1 == t, "Non-hourly archive")
            previous = t
            if panel == "pvo":
                require(len(line) == 141, "Unexpected PVO row")
                r = float(line[32:39])
                if r != 9999.99:
                    require(.32 <= r < .80, "Unexpected PVO distance")
                    distances.append(r)
                v, el, az = (float(line[j:j+7]) for j in (102,109,116))
                if v <= 0 or v >= 9999.9 or not -90 <= el <= 90 or not -180 <= az <= 180:
                    continue
                non_fill += 1
                # Product-to-sum identity supplies an independent radial projection.
                s = v*(math.cos((el+az)*math.pi/180)+math.cos((el-az)*math.pi/180))/2
            else:
                require(len(f)==18, "Unexpected COHO row")
                s, density = float(f[10]), float(f[16])
                if not (.01 <= density <= 9500 and .04 < radius(t+.5, points) <= 1.05):
                    continue
            if 125 <= s <= 1000:
                require(t not in values, "Duplicate observation")
                values[t] = s
                if panel == "pvo":
                    dv.append(v-s)
    quality["usable"] = len(values)
    if panel == "pvo":
        quality.update(distance_range=[min(distances),max(distances)], valid_flow_triplets=non_fill,
                       missing_positions=quality["hours"]-len(distances),
                       magnitude_minus_radial_quantiles_kms=np.quantile(dv,[0,.5,.95,1]).tolist())
    return values, quality


class AsOf:
    """A strict mapping for exercising the same entry point as forecast.py."""
    def __init__(self, series, issue):
        self.series, self.t = series, issue
        self.reads = []

    def get(self, t):
        if t < self.t-25 or t > self.t-2:
            raise PermissionError("Outside the frozen feature window")
        self.reads.append(t)
        return self.series.get(t)


def compare_value(value, ref, name):
    if ref is None:
        require(value == "" or value is None, f"Spurious {name}")
    elif isinstance(ref, str):
        require(value == ref, f"Unexpected {name}")
    else:
        require(abs(float(value)-ref) < 1e-8, f"Different {name}")


def rebuild(cache, out, panel):
    """Reconstruct every forecast, including missingness, before rechecking loss."""
    points, arcs = geometry(cache, panel)
    calendar = list(grid(points, arcs))
    series, qa = measurements(cache, panel, points)
    rows = read(out/(panel+"-issuance-local.csv"))
    clocks = read(out/(panel+"-calendar.csv"))
    require(len(rows)==len(calendar)==len(clocks), "Unexpected issue count")
    models = design()["models"]
    which = {"psp":"solo", "solo":"psp", "solo_later":"psp", "pvo":"h2"}[panel]
    fit, other = models[which], models["h1"] if panel=="pvo" else None
    prefix = 0
    blocked = 0
    for i, ((t, group), r, key) in enumerate(zip(calendar, rows, clocks)):
        require(key == {k:r[k] for k in key} and utc(r["issue_utc"]) == t and
                utc(r["target_utc"]) == t+24 and r["group"] == group, "Wrong calendar key")
        w = [series.get(h) for h in range(t-25,t-1)]
        recent = sorted(x for x in w[-12:] if x is not None)
        last = w[-1]
        count = lambda n: n-w[-n:].count(None)
        strict = last is not None and count(6)>3 and count(24)>17
        m = len(recent)
        med = .5*(recent[m//2]+recent[(m-1)//2]) if m>8 else None
        def eval_ar(fit):
            if fit is None or last is None:
                return None
            beta = fit["slope"]/fit["scale"]
            return (fit["intercept"]-beta*fit["mean"])+last*beta
        a, alt = eval_ar(fit), eval_ar(other)
        expected = dict(n6=count(6), n12=m, n24=count(24),
                        state="strict" if strict else "sparse" if last is not None else "absent",
                        strict=a if strict else None, relaxed=a, median=med, h1_relaxed=alt,
                        h1_strict=alt if strict else None, constant=400., last=last or 400.)
        guard = AsOf(series, t)
        live = issue_one(guard, t, fit, other)
        require(sorted(guard.reads)==list(range(t-25,t-1)), "Wrong lag set")
        for k,v in expected.items():
            compare_value(r[k],v,k)
            compare_value(live[k],v,k)
        if i%211 == 0 or i+1 == len(calendar):
            limited = {t-j:series[t-j] for j in range(2,26) if t-j in series}
            require(issue_one(limited,t,fit,other)==live, "Forecast changed on prefix")
            limited.update({h:901.25 for h in range(t-1,t+26)})
            require(issue_one(limited,t,fit,other)==live, "Forecast changed with future")
            for k in (t-26,t-1,t,t+24):
                try:
                    guard.get(k)
                except PermissionError:
                    blocked += 1
                else:
                    raise AssertionError("Negative control failed")
            prefix += 1
    qa.update(issues=len(rows), prefixes=prefix, forbidden_reads_blocked=blocked,
              lag_calls=24*len(rows))
    return rows, np.array([series.get(t+24,np.nan) for t,_ in calendar]), qa
