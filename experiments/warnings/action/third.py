"""Exact payload corroboration at a third site. No operational receipt clock."""

import json
import re
import sys
from collections import defaultdict
from datetime import date, datetime
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from collector import bulletin, observations, plan
from common import CUT, DAY, between, digest, money, need, read, save, write

FIRST = date(2024, 10, 10)
LAST = date(2025, 3, 19)
SOURCE = "https://iswa.gsfc.nasa.gov/iswa_data_tree/index/geomagnetic/Forecast_Kp/NOAA-SWPC-3-day/"


def index(folder):
    refs = {}
    for stem in ("2024_10_", "sample", "2024_12_", "2025_01_", "2025_02_", "2025_03_"):
        text = (folder / (stem + ".html")).read_text(encoding="utf8")
        items = re.findall(
            r'href="(\d{8}_\d{6}_3-day-forecast\.txt)".*?right">(....-..-.. ..:..)', text
        )
        for name, t in items:
            need(name not in refs and "20241007" <= name[:8] <= "20250318", "Third-site roster")
            refs[name] = t.replace(" ", "T")
    need(len(refs) == 738, "File count")
    for name, minute in sorted(refs.items()):
        obj = folder / "text" / name
        rec = json.loads((obj.parent / (name + ".json")).read_bytes())
        link = SOURCE + name[:4] + "/" + name[4:6] + "/" + name
        need(rec["url"] == link, "Unexpected link")
        ok = rec["result"] == "ok"
        if ok:
            need(digest(obj) == rec["sha256"] and rec["modified"] <= CUT, "Third-site bytes")
        yield dict(
            name=name,
            listing=minute,
            modified=rec.get("modified", "") if ok else "",
            sha256=rec.get("sha256", "") if ok else "",
            status="verified" if ok else "unavailable",
            url=link,
        )


def aligned(data, book, out):
    docs = {r["endpoint_sha256"]: r for r in read(data / "digests.csv") if r["group"] == "ncei"}
    need(len(docs) == 2178, "Dated digests")
    identity = {r["sha256"]: r for (s, t), r in book.items() if s == "ncei"}
    log = []
    dates = defaultdict(list)
    for event in read(data / "iswa.csv"):
        match = docs.get(event["sha256"])
        hit = match["original_sha256"] if match else ""
        stamp = event["modified"]
        ok = bool(stamp and stamp[:16] == event["listing"] and stamp <= CUT)
        slot = ""
        if match:
            slot = identity[hit]["scheduled_utc"]
            if ok:
                dates[hit].append(stamp)
        log.append(
            dict(
                name=event["name"],
                verified=int(event["status"] == "verified"),
                consistent_minute=int(ok),
                original=hit,
                slot=slot,
                modified=stamp,
            )
        )
    write(out / "third-matches.csv", log)
    need(len(log) == 738, "Directory entries")
    return {d: min(v) for d, v in dates.items()}, dict(
        attempted=len(log),
        retrieved=sum(x["verified"] for x in log),
        consistent=sum(x["consistent_minute"] for x in log),
        matched=sum(bool(x["original"]) for x in log),
        eligible_identities=len(dates),
        acquired_digests=len(set(r["sha256"] for r in read(data / "iswa.csv") if r["sha256"])),
    )


def compare(data, out):
    book = bulletin(data)
    stamps, stats = aligned(data, book, out)
    limited = {k: v for k, v in book.items() if k[0] == "ncei" and v["sha256"] in stamps}
    strict = {
        k: dict(v, stamp_utc=max(stamps[v["sha256"]], v["stamp_utc"])) for k, v in limited.items()
    }
    modes = {
        "iem": (book, "iem"),
        "ncei": (book, "ncei"),
        "matched_only": (limited, "ncei"),
        "also_modified": (strict, "ncei"),
    }
    schedule = list(between(FIRST, LAST))
    need(len(schedule) == 161, "Historical scheduled dates")
    chosen = {s: [plan(b, f, d, "end") for d in schedule] for s, (b, f) in modes.items()}
    ref = chosen["ncei"]
    y = dict(observations(data))
    scores = []
    table = []
    catalog = []
    for d in schedule:
        slot = datetime.fromisoformat(str(d - DAY) + "T12:30:00Z")
        v = book.get(("ncei", slot))
        due = str(d - DAY) + "T12:35:00Z"
        stamp = stamps.get(v["sha256"], "") if v else ""
        catalog.append(
            dict(
                target=d,
                slot=slot.isoformat().replace("+00:00", "Z"),
                ncei=v["sha256"] if v else "",
                third=stamp,
                by_cut=int(bool(stamp) and stamp <= due),
            )
        )
    stats.update(
        scheduled=len(schedule),
        ncei_noon=sum(bool(t["ncei"]) for t in catalog),
        matched_noon=sum(bool(t["third"]) for t in catalog),
        noon_by_cut=sum(t["by_cut"] for t in catalog),
    )
    for task, s in product(("D4", "D5"), modes):
        k = task == "D4"

        def value(s):
            return s[2][:8] if k else s[2][8]

        def loss(r, z):
            return sum(abs(a - b) for a, b in zip(value(r), z[:8])) if k else (value(r) - z[8]) ** 2

        cur = chosen[s]
        costs = [
            (loss(pair[0], y[str(d)]), loss(pair[1], y[str(d)])) for d, pair in zip(schedule, cur)
        ]
        den = len(schedule) * (24 if k else 10000)
        scores.append(
            dict(
                task=task,
                source=s,
                n=len(cur),
                newest=sum(p[0][0] == 0 for p in cur),
                any_report=sum(p[0][0] < 4 for p in cur),
                different_slot=sum(a[0][0] != b[0][0] for a, b in zip(cur, ref)),
                different_prediction=sum(value(a[0]) != value(b[0]) for a, b in zip(cur, ref)),
                different_prior=sum(value(a[1]) != value(b[1]) for a, b in zip(cur, ref)),
                different_actions=sum(value(a[0]) != value(a[1]) for a in cur),
                include=money(sum(a for a, b in costs), den),
                withhold=money(sum(b for a, b in costs), den),
                gain=money(sum(b - a for a, b in costs), den),
            )
        )
        for d, (q, t), (u, v) in zip(schedule, cur, costs):
            table.append(
                dict(
                    task=task,
                    source=s,
                    target=d,
                    include_slot=q[0],
                    withhold_slot=t[0],
                    include_doc=q[1],
                    withhold_doc=t[1],
                    include_loss=u,
                    withhold_loss=v,
                )
            )
    save(out / "third.json", stats)
    write(out / "third-noon.csv", catalog)
    write(out / "third.csv", scores)
    write(out / "third-ledger.csv", table)


if __name__ == "__main__":
    folder, out = map(Path, sys.argv[1:])
    write(out, index(folder))
