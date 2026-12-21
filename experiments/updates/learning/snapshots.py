"""Make training and outcome-free test rows. Only Python's standard library is needed.

Each row contains only one target and that decision's available versions.
Read XRA for earlier training outcomes. Never import a GOES science label.
"""

import argparse
import csv
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from itertools import islice
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
KP = HERE.parent / "kp"
FLARE = HERE.parent / "flare"
PROTOCOL = "7da984933cbc7de17c8d32f6efd03882807f7dec659f22bd1b64789b9068d55d"
CUT = "2025-02-01T00:00:00Z"
KEY = ["task", "period", "clock", "cycle", "scheduled_utc", "decision_utc", "target_utc"]
VALUES = [f"value_{i}" for i in range(4)]
READY = [f"ready_{i}_utc" for i in range(4)]
PERIODS = {
    "train": ("2023-01-01", "2025-01-01"),
    "2025": ("2025-02-03", "2026-01-01"),
    "2026": ("2026-01-01", "2026-10-01"),
}
DAY = timedelta(days=1)
INPUTS = {
    KP / "data/updates.csv": "4608ece4d429a2f53b72fa3cdb9346ff2c8dece23450a51720e244c215752a11",
    KP
    / "data-2026/updates.csv": "39f8efc50f808a15aa1303e7b0464d10c881263a8ff8656b57b96ae62983e451",
    KP / "sources.json": "62961c7dfb263692b21e898b04af93b68352df56c0990933e5c1cfbf9e9aebb0",
    KP
    / "data/observations.csv": "7b6fb3e76570a0b3fdf39c7d58a430f2b0d9b90849c511622c8c9bfb95073c8d",
    FLARE / "sources.json": "d62aa9b2364780f087eab1080f68d1c7d296977556675bc17efaeed93625aa39",
    FLARE / "forecasts.csv": "d82e63f5f3cd201e0731190274b8b92d7f07100f041a23fe2d950b8dcc4214ef",
    FLARE / "data/reports.csv": "31c5a9d94b550ae4fcd0061329a0931b8191e2ddcc63c946528f16493b0fa6a2",
    FLARE / "data/xra.csv": "f3c848b00ed028ecdf5d2ad8196ff12e120269e1d456666fd7912280220e8223",
}


def need(v, why):
    if not v:
        raise ValueError(why)


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def write_json(path, obj):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(obj, f, indent=2, allow_nan=False)
        f.write("\n")


def utc(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def rows(file):
    with file.open("r", encoding="utf8", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def dates(period):
    start, end = map(datetime.fromisoformat, PERIODS[period])
    for i in range((end - start).days):
        yield start + i * DAY


def training():
    meta = json.loads((KP / "sources.json").read_bytes())["modified"]
    release = {
        str(y): utc(parsedate_to_datetime(meta[f"Kp_def{y}.wdc"]).astimezone(timezone.utc))
        for y in (2023, 2024)
    }
    need(max(release.values()) < CUT, "GFZ annual copy later than training")
    results = {}
    for z in islice(rows(KP / "data/observations.csv"), 731 * 8):
        t = z["target_utc"]
        need("2023" <= t < "2025", "Non-training outcome")
        results["D4", t] = int(int(z["kp_thirds"]) >= 15), release[t[:4]]
    meta = json.loads((FLARE / "sources.json").read_bytes())
    status = {}
    for z in islice(rows(FLARE / "data/reports.csv"), 732):
        d = z["date"]
        need("2022-12-31" <= d < "2025", "Out-of-fold XRA report")
        file = d.replace("-", "") + "events.txt"
        stamp = meta[file]["modified"]
        need(stamp < CUT, "XRA label release")
        status[d] = (z["status"] == "ok", stamp)
    active = set()
    for z in rows(FLARE / "data/xra.csv"):
        if z["date"] >= "2025":
            break
        if z["peak_utc"] and z["class"].startswith("X"):
            active.add(z["peak_utc"][:10])
    for t in dates("train"):
        day = utc(t)[:10]
        a, b = status[day], status[utc(t - DAY)[:10]]
        label = int(day in active) if a[0] and b[0] else ""
        results["D5", utc(t)] = label, max(a[1], b[1])
    need(len(results) == 731 * 9, "Training duplicates")
    return results


def versions():
    v = {}
    for name in ("data", "data-2026"):
        for r in rows(KP / name / "updates.csv"):
            if r["issued_utc"]:
                v["D4", r["target_utc"], r["scheduled_utc"]] = (
                    r["issued_utc"],
                    r["modified_utc"],
                    int(r["kp_thirds"]) / 3,
                )
    for r in rows(FLARE / "forecasts.csv"):
        if r["archive"] == "ncei" and r["state"] == "ok":
            v["D5", r["target_utc"], r["scheduled_utc"]] = (
                r["issued_utc"],
                r["archive_utc"],
                int(r["r3_pct"]) / 100,
            )
    return v


def snapshot(task, period, clock, j, slots, target, v):
    nominal = slots[j]
    received = clock == "modified_5"
    due = utc(datetime.fromisoformat(nominal[:-1]) + timedelta(minutes=5 if received else 0))
    need((nominal < CUT) == (period == "train"), "Train/test issue boundary")
    data = [""] * 4
    times = [""] * 4
    for i in range(j + 1):
        item = v.get((task, target, slots[i]))
        if not item:
            continue
        issue, modified, x = item
        if period == "train" and modified >= CUT:
            continue
        ready = max(issue, modified) if received else issue
        if ready <= due:
            data[i], times[i] = x, ready
    return [task, period, clock, j, nominal, due, target, *data, *times]


def build(out):
    need(digest(HERE / "protocol.md") == PROTOCOL, "Design")
    for p, h in INPUTS.items():
        need(digest(p) == h, "Changed " + p.name)
    labels = training()
    v = versions()
    out.mkdir(parents=True, exist_ok=False)
    streams = {}
    counts = {}
    for filename, periods in [("train", ["train"]), ("test", ["2025", "2026"])]:
        file = out / (filename + ".csv")
        train = filename == "train"
        with file.open("x", newline="", encoding="utf8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(KEY + VALUES + READY + (["event", "label_copy_utc"] if train else []))
            for task in ("D4", "D5"):
                for part in periods:
                    for clock in ("modified_5", "header"):
                        for j in range(4):
                            n = 0
                            for day in dates(part):
                                slots = [
                                    utc(day - timedelta(minutes=2850 - 720 * i)) for i in range(4)
                                ]
                                for h in range(0, 24, 3 if task == "D4" else 24):
                                    t = utc(day + timedelta(hours=h))
                                    row = snapshot(task, part, clock, j, slots, t, v)
                                    if train:
                                        row.extend(labels[task, t])
                                    w.writerow(row)
                                    n += 1
                            counts[f"{task}/{part}/{clock}/{j}"] = n
        streams[file.name] = digest(file)
    info = dict(protocol=PROTOCOL, fit_utc=CUT, files=streams, counts=counts)
    spec = HERE / "snapshots.json"
    if spec.is_file():
        need(json.loads(spec.read_bytes()) == info, "Released table mismatch")
    write_json(out / "snapshots.json", info)
    print(streams, sum(counts.values()), "dated rows")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    build(p.parse_args().out)
