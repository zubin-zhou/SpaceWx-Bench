"""Preserve historical version identity. There is no estimate of delivery here."""

from collections import defaultdict
from datetime import date, datetime, timedelta
from itertools import product

from choose import issued
from common import (
    DAY,
    between,
    digest,
    money,
    need,
    original,
    read,
    season,
    write,
)
from fit import LEVEL
from impact import PAIRS, tag

MARKS = ("end", "start", "print_end", "print_start")
SOURCES = ("iem", "ncei")
DEFAULT = (6,) * 8 + (5,)
FIVE = timedelta(minutes=5)
time = datetime.fromisoformat
check = {
    "captures.csv": "f43200b6bf22f7a56ae86a0d469f2bd272141fc7f3804d288d2dd2a45dd0f370",
    "digests.csv": "190980473e13992d96d186f7267a95756b3a9c7f47c6397a3742569ce91ba283",
}


def inventory(data):
    for file, value in check.items():
        need(digest(data / file) == value, "Capture file " + file)
    byname = {}

    def note(member, orig, issue, slot, day):
        need(member not in byname, member)
        byname[member] = (orig, issue, slot, day)

    for r in read(data / "earlier.csv"):
        d = r["date"]
        note(d.replace("-", "") + "RSGA.txt", r["doc"], r["issue"], d + "T22:00:00Z", d)
    for r in original(data, "documents"):
        if r["kind"] == "RSGA":
            d = r["origin"]
            note(r["filename"], r["sha256"], r["issued_utc"], d + "T22:00:00Z", d)
    for r in original(data, "messages"):
        if r["archive"] == "ncei":
            note(
                r["member"],
                r["sha256"],
                r["issued_utc"],
                r["scheduled_utc"],
                r["scheduled_utc"][:10],
            )
    d = defaultdict(list)
    for r in read(data / "digests.csv"):
        orig, issue, slot, day = byname.pop(r["member"])
        need(r["original_sha256"] == orig, "Dated copy")
        d[r["product"], r["cdx_digest"]].append((r, issue, slot, day))
    need(not byname, "Coverage")
    return d


def crosswalk(data):
    docs = inventory(data)
    for r in read(data / "captures.csv"):
        items = docs[r["product"], r["digest"]]
        dt = time(r["stamp"])
        isradio = r["product"] == "sgarf"
        need(dt <= time("2026-09-30T23:59:59Z") and r["archive"] in ("IA", "PT"), "Capture date")
        link = ""
        if r["direct_sha256"]:
            need(
                len(items) == 1 and r["direct_sha256"] == items[0][0]["endpoint_sha256"],
                "Historical bytes",
            )
            link = "https://web.archive.org/web/" + dt.strftime("%Y%m%d%H%M%S") + "id_/" + r["url"]
        common = dict(
            archive=r["archive"],
            product=r["product"],
            stamp=r["stamp"],
            original=r["url"],
            cdx=r["digest"],
            matches=len(items),
            replay=link,
        )
        if len(items) != 1:
            yield dict(
                **common,
                group="ambiguous" if items else "unmatched",
                member="",
                sha256="",
                slot="",
                issue="",
                age_seconds="",
                clock="",
                deadline="",
                status="unresolved",
                by_next="",
            )
            continue
        doc, issue, slot, day = items[0]
        origin = time(slot)
        cut = origin + (timedelta(hours=1) if isradio else FIVE)
        delta = int((dt - origin).total_seconds())
        key = "23" if isradio else slot[11:16]
        after = time(issue) + timedelta(seconds=59) <= dt
        status = "before_minute_end" if not after else "by_cut" if dt <= cut else "later"
        yield dict(
            **common,
            group=doc["group"],
            member=doc["member"],
            sha256=doc["original_sha256"],
            slot=slot,
            issue=issue,
            age_seconds=delta,
            clock=key,
            deadline=cut.isoformat().replace("+00:00", "Z"),
            status=status,
            by_next=int(after and dt <= cut + DAY) if isradio else "",
        )


def hints(panel, indices):
    docs = {v["doc"] for v in panel if v["pair"]}
    valid = [r for r in indices if r["sha256"] in docs]
    seen = {r["sha256"] for r in valid if r["status"] == "by_cut"}
    tomorrow = {r["sha256"] for r in valid if r["by_next"] == 1}
    need(seen <= tomorrow <= docs and len(docs) == sum(v["pair"] for v in panel), "Report list")
    return seen, tomorrow


def more(v, kept, i):
    g = [sum(t["rows"][i]) for t in v if t["pair"]]
    known = sum(max(0, sum(t["rows"][i])) for t in v if t["doc"] in kept)
    extra = sorted(
        [sum(t["rows"][i]) for t in v if t["pair"] and t["doc"] not in kept], reverse=True
    )
    bottom = sum(min(x, 0) for x in g)
    value = bottom + known
    count = 0
    for x in extra:
        if value > 0 or x <= 0:
            break
        value += x
        count += 1
    return bottom + known, count if value > 0 else None


def coverage(data, panels, out):
    events = list(crosswalk(data))
    need(len(events) == 759 and sum(bool(x["replay"]) for x in events) == 7, "CDX coverage")
    write(out / "matched.csv", events)
    counts = defaultdict(list)
    for r in events:
        counts[r["product"], r["archive"], r["group"], r["clock"], r["status"]].append(r)
    result = []
    for key, rows in sorted(counts.items()):
        times = [r["age_seconds"] for r in rows]
        result.append(
            dict(
                product=key[0],
                archive=key[1],
                group=key[2],
                slot=key[3],
                status=key[4],
                entries=len(rows),
                digest_ids=len({r["cdx"] for r in rows}),
                matched_documents=len({r["sha256"] for r in rows if r["sha256"]}),
                first=min(times),
                last=max(times),
            )
        )
    write(out / "capture-counts.csv", result)
    cert = []
    for k, v in panels.items():
        seen, later = hints(v, events)
        n = sum(t["N"] for t in v)
        for j, pair in enumerate(PAIRS):
            base, before = more(v, set(), j)
            worst, extra = more(v, seen, j)
            cert.append(
                dict(
                    clock=k,
                    change=tag(pair),
                    files=sum(t["pair"] for t in v),
                    keys=n,
                    by_cut=len(seen),
                    by_next=len(later),
                    confirmed_positive=sum(sum(t["rows"][j]) > 0 for t in v if t["doc"] in seen),
                    lowest_without=money(base, n * LEVEL),
                    lowest_assuming=money(worst, n * LEVEL),
                    min_confirmations=before,
                    additional_needed=extra,
                )
            )
    write(out / "confirmation.csv", cert)


def bulletin(data):
    book = {}
    for r in original(data, "messages"):
        s = r["archive"]
        if r["status"] != dict(iem="chosen", ncei="retained")[s]:
            continue
        key = (s, time(r["scheduled_utc"]))
        need(key not in book, "Slot duplicated")
        book[key] = r
    need(len(book) == 4221, "Editions")
    return book


def plan(book, src, d, clock):
    base = time(str(d - DAY) + "T12:30:00Z")
    due = base + FIVE
    pad = timedelta(seconds=59 if clock.endswith("end") else 0)
    slots = []
    for i in range(4):
        slot = base - timedelta(hours=12 * i)
        r = book.get((src, slot))
        if not r:
            continue
        stamp = time(r["issued_utc"]) + pad
        if not clock.startswith("print"):
            stamp = max(stamp, time(r["stamp_utc"]) + (pad if src == "iem" else timedelta()))
        if stamp > due:
            continue
        fields = ["kp%02d" % i for i in range(0, 24, 3)] + ["r3"]
        pred = tuple(int(r["d" + str((d - slot.date()).days) + "_" + k]) for k in fields)
        need(all(0 <= p <= 27 for p in pred[:8]) and 0 <= pred[8] <= 100 and due.date() < d, "D4/5")
        slots.append((i, r["sha256"], pred))
    slots.append((4, "", DEFAULT))
    return slots[0], next(v for v in slots if v[0] > 0)


def observations(data):
    kp = {}
    for f in ("kp", "kp26"):
        for r in original(data, f):
            need(r["target_utc"] not in kp, "Kp repeats")
            kp[r["target_utc"]] = int(r["kp_thirds"])
    events = {t["target_utc"][:10]: int(t["flux"]) * 100 for t in original(data, "flare")}
    need(len(kp) == 8 * 1369 and len(events) == 1369, "Verification count")
    for d, x in events.items():
        yield d, tuple(kp[d + "T%02d:00:00Z" % j] for j in range(0, 24, 3)) + (x,)


def channels(data, out):
    book = bulletin(data)
    dates = list(between(date(2023, 1, 1), date(2026, 9, 30)))
    plans = {
        (s, clock, str(d)): plan(book, s, d, clock)
        for s, clock, d in product(SOURCES, MARKS, dates)
    }
    targets = dict(observations(data))
    rows = []
    bounds = []

    def value(pred, y, task):
        return (
            sum(abs(a - b) for a, b in zip(pred[:8], y[:8]))
            if task == "D4"
            else (pred[8] - y[8]) ** 2
        )

    def numbers(pl, j, task):
        return pl[j][2][:8] if task == "D4" else pl[j][2][8]

    for which, task in product(("2023-25", "2026"), ("D4", "D5")):
        days = [str(d) for d in dates if season(str(d)) == which]
        den = (24 if task == "D4" else 10000) * len(days)
        changes = {}
        for s, clock in product(SOURCES, MARKS):
            now = [plans[s, clock, t] for t in days]
            ref = [plans[s, "end", t] for t in days]
            costs = [
                [value(p[j][2], targets[t], task) for p, t in zip(now, days)] for j in range(2)
            ]
            gain = [v - u for u, v in zip(*costs)]
            changes[s, clock] = gain
            rows.append(
                dict(
                    period=which,
                    task=task,
                    source=s,
                    clock=clock,
                    n=len(days),
                    newest=sum(p[0][0] == 0 for p in now),
                    any_report=sum(p[0][0] != 4 for p in now),
                    different_file=sum(p[0][1] != q[0][1] for p, q in zip(now, ref)),
                    different_old=sum(p[1][1] != q[1][1] for p, q in zip(now, ref)),
                    different_prediction=sum(
                        numbers(p, 0, task) != numbers(q, 0, task) for p, q in zip(now, ref)
                    ),
                    different_prior=sum(
                        numbers(p, 1, task) != numbers(q, 1, task) for p, q in zip(now, ref)
                    ),
                    useful_pairs=sum(numbers(p, 0, task) != numbers(p, 1, task) for p in now),
                    include=money(sum(costs[0]), den),
                    withhold=money(sum(costs[1]), den),
                    gain=money(sum(gain), den),
                    gain_on_latest=money(
                        sum(gain), max(1, sum(p[0][0] == 0 for p in now)) * den // len(days)
                    ),
                )
            )
        for clock in MARKS:
            a, b = [changes[s, clock] for s in SOURCES]
            datepairs = [(plans["iem", clock, t], plans["ncei", clock, t]) for t in days]
            bounds.append(
                dict(
                    period=which,
                    task=task,
                    clock=clock,
                    n=len(days),
                    new_slot_changes=sum(p[0][0] != q[0][0] for p, q in datepairs),
                    different_prediction=sum(
                        numbers(p, 0, task) != numbers(q, 0, task) for p, q in datepairs
                    ),
                    different_gain=sum(x != y for x, y in zip(a, b)),
                    iem=money(sum(a), den),
                    ncei=money(sum(b), den),
                    delta=money(sum(a) - sum(b), den),
                    lower=money(sum(map(min, a, b)), den),
                    upper=money(sum(map(max, a, b)), den),
                )
            )
    write(out / "clocks.csv", rows)
    write(out / "channel-ranges.csv", bounds)


def clock_changes(forecasts, out):
    tab = issued(forecasts)
    rows = []
    for period in ("2024", "2025", "2026", "all"):
        for h in (21, 45, 69):
            docs = [
                (doc[h], tab["printed"][d][h])
                for d, doc in tab["recent"].items()
                if h in doc and (period == "all" or doc[h]["target"].startswith(period))
            ]
            rows.append(
                dict(
                    period=period,
                    lead=h,
                    scheduled=len(docs),
                    eligible=sum(int(p["pair"]) for p, q in docs),
                    printed=sum(int(q["pair"]) for p, q in docs),
                    files=sum(p["doc"] != q["doc"] for p, q in docs),
                    **{
                        a: sum(abs(int(p[a]) - int(q[a])) > 1 for p, q in docs)
                        for a in ("x", "f", "H", "H_plus", "G", "G_plus", "direction")
                    },
                )
            )
    write(out / "clock-radio.csv", rows)
