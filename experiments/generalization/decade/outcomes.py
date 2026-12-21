"""Trace catalog labels and definitive GFZ Kp to the historical source inventories."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
import re

from fetch_history import FIRST, END, PRED, names
from messages import HERE, DESIGN, SELECTION, digest, require, FLARE
from read_bulletins import CUTOFF, rows, utc, save_csv
from make_labels import edited
from build import wdc

NOTES = "681adc246d05382bef70e656b8693be4f70fe503338e7aa749d241bcf9a378d9"
HISTORY = "4245230dc383c0ec02b202de616263a661debf3d2b0e6ec9f2cfdaf88121a918"
DAY = timedelta(days=1)
LIMIT = Decimal("0.0001")


def read_science(path, yr):
    previous = None
    for r in rows(path):
        key = r["flare_id"]
        t = datetime.fromisoformat(r["start_time"])
        u = datetime.fromisoformat(r["time"])
        require(
            u.year == yr and FIRST <= u < END and t <= u and key == t.strftime("%Y%m%d%H%M"),
            "Science peak",
        )
        require(not r["end_time"] or u <= datetime.fromisoformat(r["end_time"]), "End time")
        require(previous is None or previous < u, "Peak order")
        previous = u
        source = r["xrsb_irrad_source"]
        require(source in {f"GOES-{k}" for k in range(8, 20)}, "Unexpected platform")
        require(Decimal("1e-12") < Decimal(r["xrsb_irrad"]) < Decimal("0.101"), "Flux")
        require(
            r["peak_saturated"] == "0" and re.fullmatch(r"[ABCMX]\d+\.\d+", r["flare_class"]),
            "Class or saturation",
        )
        yield (
            key,
            utc(t),
            utc(u),
            r["xrsb_irrad"],
            r["flare_class"],
            source,
            int(bool(r["end_time"])),
        )
    require(previous is not None, "Empty annual catalog")


def by_day(events, edited_rows, coverage):
    counts = defaultdict(Counter)
    seen = set()
    for key, t, u, peak, code, satellite, flag in events:
        require(key not in seen, "Flare ID repeated")
        seen.add(key)
        old = int(satellite.split("-")[1]) <= 15
        v = Decimal(peak)
        scaled = v * Decimal("0.70") if old else v
        c = counts[u[:10]]
        c["flares"] += 1
        c["legacy"] += int(old)
        c["threshold"] += int(v >= LIMIT)
        c["x"] += int(code.startswith("X"))
        c["scale"] += int(scaled >= LIMIT)
    bad = set()
    for date, state, total in coverage:
        if state != "ok":
            bad.add(date)
            bad.add((datetime.fromisoformat(date) + DAY).date().isoformat())
    for *_, cls, peak in edited_rows:
        if peak:
            counts[peak[:10]]["edited"] += int(cls.startswith("X"))
    for i in range((END - FIRST).days):
        t = FIRST + i * DAY
        d = t.date().isoformat()
        c = counts[d]
        vals = [int(c[k] > 0) for k in ("threshold", "x", "scale")]
        vals.append("" if d in bad else int(c["edited"] > 0))
        yield [utc(t), c["flares"], c["legacy"], c["threshold"], *vals, int(len(set(vals)) != 1)]


def run(xrs, kp, out):
    checks = {
        "design.md": DESIGN,
        "curation.md": SELECTION,
        "messages.csv": PRED,
        "verification.md": NOTES,
    }
    for name, sha in checks.items():
        require(digest(HERE / name) == sha, "Protocol or predictions changed")
    lock = HERE.parent / "dispatch/history.json"
    require(digest(lock) == HISTORY, "Archive for definitive GFZ indices")
    wdc_lock = json.loads(lock.read_bytes())["indices"]
    sources = json.loads((HERE / "sources.json").read_bytes())
    require(list(sources) == list(names()), "Record inventory")
    seam = "20221231events.txt"
    require(
        sources[seam] == json.loads((FLARE / "sources.json").read_bytes())[seam], "New Year overlap"
    )
    kprows = []
    peaks = []
    xra = []
    files = []
    for year in range(FIRST.year, END.year):
        name = f"Kp_def{year}.wdc"
        require(digest(kp / name) == wdc_lock[name], "Changed Kp archive")
        for date, v in sorted(wdc(year, (kp / name).read_bytes()).items()):
            for b, value in enumerate(v):
                kprows.append([date.isoformat() + f"T{b * 3:02d}:00:00Z", value])
    for name, item in sources.items():
        if not item.get("missing"):
            require(
                item["modified"] <= CUTOFF and item["sha256"] == digest(xrs / name),
                "Changed file " + name,
            )
        if name.endswith(".csv"):
            require(not item.get("missing"), "Missing annual GOES file")
            peaks.extend(read_science(xrs / name, int(name.split("_y")[1][:4])))
        else:
            t = datetime.strptime(name[:8], "%Y%m%d")
            state, cnt = (
                ("missing", 0)
                if item.get("missing")
                else (("empty", 0) if item.get("empty") else edited(xrs / name, t, xra))
            )
            files.append((t.date().isoformat(), state, cnt))
    output = list(by_day(peaks, xra, files))
    require(
        len(output) == 3652 and len(kprows) == 8 * len(output) and len(files) == 3653, "Coverage"
    )
    out.mkdir(exist_ok=False, parents=True)
    save_csv(
        out / "peaks.csv",
        "flare_id start_utc peak_utc xrsb_w_m2 flare_class spacecraft end_recorded".split(),
        peaks,
    )
    save_csv(
        out / "xra.csv", "date line event station begin maximum band class peak_utc".split(), xra
    )
    save_csv(out / "reports.csv", ["date", "status", "records"], files)
    save_csv(
        out / "days.csv",
        "target_utc flares legacy_peaks threshold_peaks flux code scale edited uncertain".split(),
        output,
    )
    save_csv(out / "observations.csv", ["target_utc", "kp_thirds"], kprows)
    seal = {p.name: digest(p) for p in sorted(out.glob("*.csv"))}
    seal["sources.json"] = digest(HERE / "sources.json")
    (out / "digests.json").write_bytes((json.dumps(seal, indent=2) + "\n").encode())
    print(len(peaks), "science peaks", len(xra), "edited", Counter(s for d, s, c in files))
    print(len(output), "days", len(kprows), "bins")
    print("Outcome states", Counter(tuple(r[4:8]) for r in output))
    print("Label seal", digest(out / "digests.json"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("xrs", "kp", "out"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    run(a.xrs, a.kp, a.out)
