"""Evaluate every target day, holding deadlines fixed across changes of convention."""

import argparse
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
import json
import numpy as np
from threadpoolctl import threadpool_limits
from pair import require, content, digest, bootstrap, contrast, paired_difference, csv_rows

HERE = Path(__file__).resolve().parent
KP = HERE.parent / "kp"
FLARE = HERE.parent / "flare"
D = timedelta(days=1)
START = datetime(2013, 1, 1)
STOP = datetime(2026, 10, 1)
DAYS = [START + j * D for j in range((STOP - START).days)]
PERIODS = {
    "2013-19": (2013, 2019),
    "2020-22": (2020, 2022),
    "2023-25": (2023, 2025),
    "2026Q1-Q3": (2026, 2026),
}
CLOCKS = {"wmo_5": 5, "wmo_0": 0, "wmo_1": 1, "wmo_60": 60, "printed_5": 5, "ordered_5": 5}
PRIMARY = "wmo_5"
INPUTS = {
    "design.md": "a4a43240fd529d9adf0474be7ff154139279c9df6c502f88424765122787cab9",
    "messages.csv": "3555bb93ddb04d840d466192898eb366a02f4a48c57e010aaea5fc8f465cf1d6",
    "../kp/wire.csv": "87c1fbff7821cdf4df550fe78c561e5d369e95f5decf138157abe359d8851c1c",
    "../flare/forecasts.csv": "d82e63f5f3cd201e0731190274b8b92d7f07100f041a23fe2d950b8dcc4214ef",
}
LABELS = {
    "../kp/data/observations.csv": "7b6fb3e76570a0b3fdf39c7d58a430f2b0d9b90849c511622c8c9bfb95073c8d",
    "../kp/data-2026/observations.csv": "b013ac067e6c6f30f8597d05fcf3bc60eebf04676e1aca54a4b4eb42043c34cf",
    "../flare/data/days.csv": "1564140e678fccc09e3d3b0745525ac9525179cb1b3853c85d9602405f1c6478",
    "../flare/data/peaks.csv": "77b30a1dc25979dce4656cf8956fca8c7676a838cedf662a3e1265ae7de5153b",
    "data/digests.json": "235e69ebfaaef71d042b64ca5331adc498ad32c0b83e785cf40acb1a6e9998f2",
}


def utc(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def delay(stamp, t):
    s = (datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ") - t).total_seconds()
    require(s % 60 == 0 and abs(s) < 12 * 3600, "Unexpected timing")
    return int(s / 60)


def panels():
    for key, (a, b) in list(PERIODS.items()) + [(str(y), (y, y)) for y in range(2013, 2027)]:
        idx = np.array([i for i, d in enumerate(DAYS) if a <= d.year <= b])
        yield key, idx
        if key in PERIODS:
            yield key + "-trim", idx[:-1]


def forecasts():
    for name, h in INPUTS.items():
        require(digest(HERE / name) == h, "Prediction change " + name)
    issued = {}
    for r in content(HERE / "messages.csv") + content(KP / "wire.csv"):
        if r["state"] == "chosen":
            t = r["scheduled_utc"]
            require(t not in issued, "Duplicate slot")
            issued[t] = r
    later = {}
    for r in content(FLARE / "forecasts.csv"):
        if r["archive"] == "iem":
            later[(r["target_utc"], int(r["cycle"]))] = r
    slots = (len(DAYS), 4)
    header = np.full(slots, 9999, dtype=int)
    wire = header.copy()
    values = {"Kp": np.full((*slots, 8), -1, dtype=int), "R3": np.full((*slots, 1), -1, dtype=int)}
    for i, d in enumerate(DAYS):
        for j in range(4):
            moment = d - timedelta(hours=47.5 - 12 * j)
            key = utc(moment)
            r = issued.get(key)
            day = 2 - j // 2
            if d.year >= 2023:
                q = later[utc(d), j]
                require(
                    q["scheduled_utc"] == key and (q["state"] == "absent") == (r is None), "D5 slot"
                )
                if r:
                    require(
                        q["message"] == r["member"]
                        and q["archive_utc"] == r["wmo_utc"]
                        and q["issued_utc"] == r["issued_utc"],
                        "Two different messages",
                    )
                    pct = q["r3_pct"]
            elif r:
                pct = r["r3_day" + str(day)]
            if not r:
                continue
            header[i, j] = delay(r["issued_utc"], moment)
            wire[i, j] = delay(r["wmo_utc"], moment)
            values["Kp"][i, j] = [int(r[f"day{day}_h{h:02d}"]) for h in range(0, 24, 3)]
            if pct:
                values["R3"][i, j, 0] = int(pct)
    require(
        len(issued) == 6326
        and len(later) == 5476
        and values["Kp"].max() <= 27
        and values["R3"].max() <= 100,
        "Forecast sizes or values",
    )
    require(
        len(DAYS) == 5021 and set(np.unique(values["Kp"][:3652])) <= {-1, *range(0, 28, 3)},
        "Early Kp format",
    )
    return values, header, wire


def outcomes():
    for name, h in LABELS.items():
        require(digest(HERE / name) == h, "Changed label source " + name)
    data = HERE / "data"
    for name, h in json.loads((data / "digests.json").read_bytes()).items():
        require(
            digest((HERE if name == "sources.json" else data) / name) == h,
            "Label projection " + name,
        )
    gfz = []
    for folder in (data, KP / "data", KP / "data-2026"):
        gfz += content(folder / "observations.csv")
    require(
        [r["target_utc"] for r in gfz]
        == [utc(d + timedelta(hours=h)) for d in DAYS for h in range(0, 24, 3)],
        "Kp dates",
    )
    kp = np.array([int(r["kp_thirds"]) for r in gfz]).reshape(-1, 8)
    later = content(FLARE / "data/days.csv")
    require(
        all(int(v["spacecraft"].split("-")[1]) >= 16 for v in content(FLARE / "data/peaks.csv")),
        "Later scale",
    )
    for r in later:
        r.update(scale=r["flux"], legacy_peaks="0")
    solar = content(data / "days.csv") + later
    require([r["target_utc"] for r in solar] == [utc(d) for d in DAYS], "Flare dates")
    y = {
        k: np.array([int(r[k] or -1) for r in solar]).reshape(-1, 1)
        for k in ("flux", "code", "scale", "edited", "flares", "legacy_peaks", "threshold_peaks")
    }
    y["common"] = np.where(y["edited"] >= 0, y["flux"], -1)
    y["Kp"] = kp
    return y


def timing(header, wire, clock):
    if clock == "printed_5":
        return header
    ready = np.maximum(header, wire)
    if clock == "ordered_5":
        return np.where((header <= wire) & (np.abs(header) <= 60), ready, 9999)
    return ready


def at(raw, ready, cycle, last, grace, backup):
    """Choose within a UTC day as a whole, latest eligible nominal cycle wins."""
    available = (raw[:, :, 0] >= 0) & (ready <= grace + (cycle - np.arange(4)) * 720)
    out = np.full_like(raw[:, 0, :], backup)
    which = np.full(len(raw), -1, dtype=int)
    for k in range(last + 1):
        mask = available[:, k]
        out[mask] = raw[mask, k]
        which[mask] = k
    return out, which


def routes(raw, ready, grace, backup):
    answer = {}
    for k in range(4):
        service, who = at(raw, ready, k, k, grace, backup)
        direct = np.where((who == k)[:, None], service, -1)
        answer[k] = (direct, service, who)
    return answer


def range_check(y, wild, a, b):
    # For a shared day the two Brier losses use exactly the same binary label.
    mask = (a >= 0) & (b >= 0)
    delta0 = (a - b) * (a + b)
    delta1 = delta0 - 200 * (a - b)
    observed = delta0 - 200 * (a - b) * y
    n = int(mask.sum())
    info = dict(n=n, free=int((mask & wild).sum()), affected=int((mask & wild & (a != b)).sum()))
    if n:
        lows = np.where(wild, np.minimum(delta0, delta1), observed)
        highs = np.where(wild, np.maximum(delta0, delta1), observed)
        info.update(
            low=lows[mask].mean() / 10000,
            high=highs[mask].mean() / 10000,
            observed=observed[mask].mean() / 10000,
        )
    return info


def transitions(svc, raw, ready, grace, backup):
    for j, k in [(0, 1), (1, 2), (2, 3), (0, 3)]:
        old, A, ia = svc[j]
        new, Df, idf = svc[k]
        B, ib = at(raw, ready, k, j, grace, backup)
        yield (j, k, "direct"), (new, old, None, None)
        yield (j, k, "total"), (Df, A, idf, ia)
        yield (j, k, "late"), (B, A, ib, ia)
        yield (j, k, "scheduled"), (Df, B, idf, ib)


def run(out):
    values, header, wire = forecasts()
    y = outcomes()
    output = {k: [] for k in ["coverage", "changes", "conventions", "labels", "bounds"]}
    for label, ii in panels():
        design = bootstrap([DAYS[i] for i in ii])
        targets = {k: v[ii] for k, v in y.items()}
        flux = targets["flux"]
        wild = np.logical_or.reduce([flux != targets[k] for k in ("code", "scale", "edited")])
        no_entry = targets["flares"] == 0
        extra = wild | no_entry
        output["labels"].append(
            dict(
                period=label,
                days=len(ii),
                bins=8 * len(ii),
                kp5=(targets["Kp"] >= 15).sum(),
                catalog=targets["flares"].sum(),
                legacy=targets["legacy_peaks"].sum(),
                threshold_peaks=targets["threshold_peaks"].sum(),
                no_entries=no_entry.sum(),
                positive=flux.sum(),
                code=targets["code"].sum(),
                scale=targets["scale"].sum(),
                edited=(targets["edited"] == 1).sum(),
                edited_known=(targets["edited"] >= 0).sum(),
                changed_code=(targets["code"] != flux).sum(),
                changed_scale=(targets["scale"] != flux).sum(),
                changed_edited=((targets["edited"] >= 0) & (targets["edited"] != flux)).sum(),
                free=wild.sum(),
                free_wide=extra.sum(),
            )
        )
        for task, backup in (("Kp", 6), ("R3", 5)):
            truth = "Kp" if task == "Kp" else "flux"
            alternatives = ["integer"] if task == "Kp" else ["code", "scale", "edited", "common"]
            for clock, grace in CLOCKS.items():
                ready = timing(header[ii], wire[ii], clock)
                core = {}
                for variant in [truth] + (alternatives if clock == PRIMARY else []):
                    key = truth if variant == "integer" else variant
                    target = targets[key]
                    raw = values[task][ii]
                    if variant == "integer":
                        raw = np.where(raw < 0, -1, 3 * ((raw + 1) // 3))
                    svc = routes(raw, ready, grace, backup)
                    info = dict(period=label, task=task, clock=clock, variant=variant)
                    if variant == truth:
                        for cycle, (direct, service, who) in svc.items():
                            count = Counter(who.tolist())
                            present = raw[:, cycle, 0] >= 0
                            readable = ready[:, cycle] <= grace
                            output["coverage"].append(
                                dict(
                                    **info,
                                    cycle=cycle,
                                    days=len(ii),
                                    slots=direct.size,
                                    available=present.sum(),
                                    on_time=(present & readable).sum(),
                                    inverted=(
                                        (wire[ii, cycle] < header[ii, cycle]) & present
                                    ).sum(),
                                    fractional=int(((direct >= 0) & (direct % 3 != 0)).sum())
                                    if task == "Kp"
                                    else None,
                                    fallback=count[-1],
                                    **{"from" + str(k): count[k] for k in range(4)},
                                )
                            )
                    numerators = {}
                    for ident, (a, b, ia, ib) in transitions(svc, raw, ready, grace, backup):
                        j, k, effect = ident
                        row = dict(**info, old=j, new=k, effect=effect)
                        result = contrast(task, target, a, b, design, ia, ib)
                        output["changes"].append(dict(**row, **result))
                        numerators[ident] = result["numerator"]
                        if effect == "scheduled":
                            require(
                                numerators[j, k, "total"]
                                == result["numerator"] + numerators[j, k, "late"],
                                "Timing decomposition",
                            )
                        if clock == PRIMARY:
                            if variant == truth:
                                core[ident] = (target, a, b)
                                if task == "R3":
                                    for scope, mask in (("disputes", wild), ("plus_empty", extra)):
                                        output["bounds"].append(
                                            dict(
                                                **row, scope=scope, **range_check(flux, mask, a, b)
                                            )
                                        )
                            elif variant != "common":
                                gap = paired_difference(task, (target, a, b), core[ident], design)
                                output["conventions"].append(dict(**row, **gap))
        print(label, len(ii), flush=True)
    out.mkdir(exist_ok=False, parents=True)
    for name, records in output.items():
        csv_rows(out / (name + ".csv"), records)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    with threadpool_limits(limits=1):
        run(p.parse_args().out)
