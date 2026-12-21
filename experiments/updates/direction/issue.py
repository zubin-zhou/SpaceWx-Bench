"""Issue four policies from an RSGA stream. No DSD verifier is opened here."""
import argparse
import csv
import hashlib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import io
import json
from pathlib import Path
from zipfile import ZipFile

INPUT = "dc1584058b0de9c8348a4919071e4834327824bc9e4a19c741a57a42b31191e7"
LIMIT = "2026-12-13T15:09:54Z"
WARM = date(2023, 1, 1)
START = date(2024, 1, 1)
END = date(2026, 9, 30)
LEADS = (21, 45, 69)
ONE = timedelta(days=1)
TEST = tuple(START + i * ONE for i in range((END - START).days + 1))
FIXED = {1: 4, -1: 0, 0: 2}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, obj):
    with path.open("x", encoding="utf8", newline="") as f:
        json.dump(obj, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")


def dump(path, records):
    with path.open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def stream(z, member):
    with io.TextIOWrapper(z.open(member), encoding="utf8", newline="") as fp:
        yield from csv.DictReader(fp)


def checked_time(value):
    dt = datetime.fromisoformat(value)
    need(dt.strftime("%Y-%m-%dT%H:%M:%SZ") == value and value <= LIMIT, "Archive time")
    return dt


@dataclass
class Bulletin:
    day: date
    doc: str
    available: str
    value: int
    forecasts: dict = field(default_factory=dict)


def decode(z):
    """Decode historical files once. Feed them to the policies in release order."""
    docs = {}
    for line in stream(z, "documents.csv"):
        if line["kind"] == "RSGA":
            key = line["doc"]
            need(key not in docs and key.endswith(line["sha256"][:16]), "Report key")
            docs[key] = line
    calendar, usable = set(), {}
    for row in stream(z, "report.csv"):
        key = row["doc"]
        need(key in docs, "Unknown or duplicate report")
        meta = docs.pop(key)
        if row["status"] != "ready" or meta["status"] != "ready":
            continue
        t = date.fromisoformat(row["date"])
        pub = checked_time(meta["issued_utc"]).replace(second=59)
        archive = checked_time(meta["archive_utc"])
        stamp = max(pub, archive).strftime("%Y-%m-%dT%H:%M:%SZ")
        nominal = t.isoformat() + "T20:00:00Z"
        need(nominal <= min(meta["issued_utc"], meta["archive_utc"]) and
             nominal < stamp == meta["eligible_utc"] == row["release"] <= LIMIT, "Report clock")
        need(meta["origin"] == str(t) and t not in calendar and int(row["flux"]) > 0, "Report day")
        calendar.add(t)
        usable[key] = Bulletin(t, key, stamp, int(row["flux"]))
    need(not docs and len(usable) == 1363, "Report inventory")
    for v in stream(z, "values.csv"):
        if v["doc"] not in usable or int(v["flux"] or 0) <= 0:
            continue
        b = usable[v["doc"]]
        days = (date.fromisoformat(v["date"]) - b.day).days
        need(days == int(v["position"]) in (1, 2, 3) and days not in b.forecasts, "Report lead")
        b.forecasts[days] = int(v["flux"])
    return sorted(usable.values(), key=lambda b: (b.available, b.day))


def inputs(known, origin, days):
    b = known.get(origin)
    if b is None or days not in b.forecasts:
        old = next((known[origin - j * ONE] for j in range(1, 8) if origin - j * ONE in known), None)
        x = old.value if old else 100
        return dict(pair=0, release=old.available if old else "", current="", x=x, f=x,
                    trend2=2*x, state=0, source=old.doc if old else "", lag="")
    x, f = b.value, b.forecasts[days]
    lag = known.get(origin - days * ONE)
    change = x - lag.value if lag else 0
    prod = (f - x) * change
    return dict(pair=1, release=max(b.available, lag.available if lag else ""), current=b.doc,
                x=x, f=f, trend2=2*x + change, state=(prod > 0) - (prod < 0),
                source=b.doc, lag=lag.doc if lag else "")


def value4(row, q):
    return (4 - q) * row["x"] + q * row["f"]


@dataclass
class Pool:
    losses: list = field(default_factory=lambda: [0] * 5)
    n: int = 0
    at: str = ""
    last: str = ""

    def train(self, row, report, now):
        stamp = report.available
        need(row["pair"] and row["target"] == str(report.day) and
             row["decision"] < row["target"] + "T20:00:00Z" < stamp < now, "Causality")
        for q in range(5):
            self.losses[q] += abs(value4(row, q) - 4 * report.value)
        self.n += 1
        self.last = max(self.last, row["target"])
        self.at = max(self.at, stamp)

    def best(self):
        return min(range(5), key=lambda q: (self.losses[q], abs(q - 2), q))


def weights(pools):
    return {s: (pool if pool.n else pools[0]).best() for s, pool in pools.items()}


def simulate(bulletins, lead, warm=WARM, start=START, end=END):
    """Store each view at decision time. Train only when its report later arrives."""
    need(lead in LEADS and warm <= start <= end, "Replay schedule")
    days = (lead + 3) // 24
    # Two cursors implement <= for inputs and < for feedback at the same clock.
    known, history = {}, {}
    offered = trained = 0
    pools = {s: Pool() for s in (1, -1, 0)}
    decisions = []
    frozen = None
    for i in range((end - warm).days + 1):
        target = warm + i * ONE
        origin = target - days * ONE
        clock = str(origin) + "T23:00:00Z"
        while offered < len(bulletins) and bulletins[offered].available <= clock:
            b = bulletins[offered]
            need(b.day <= origin and b.day not in known, "Lookahead or duplicate")
            known[b.day] = b
            offered += 1
        while trained < offered and bulletins[trained].available < clock:
            b = bulletins[trained]
            if b.day >= warm:
                old = history[b.day]
                if old["pair"]:
                    pools[0].train(old, b, clock)
                    if old["state"]:
                        pools[old["state"]].train(old, b, clock)
            trained += 1
        row = dict(target=str(target), lead=lead, decision=clock, **inputs(known, origin, days))
        need(row["release"] <= clock, "Future input")
        history[target] = row
        if target < start:
            continue
        now = weights(pools)
        if target == start:
            frozen = now.copy()
            snapshot = [dict(lead=lead, decision=clock, pool=s, n=p.n, at=p.at, last=p.last,
                             q=frozen[s], loss4=" ".join(map(str, p.losses))) for s,p in pools.items()]
        s = row["state"]
        row["conditional"] = int(s != 0 and pools[s].n > 0)
        for name, group in (("C", 0), ("D", s)):
            pool = pools[group] if pools[group].n else pools[0]
            need(pool.at < clock and pool.last < str(target), "Late fit")
            for key in ("n", "at", "last"):
                row[name + "_" + key] = getattr(pool, key)
        for name, q in (("C", now[0]), ("D", now[s]), ("fixed", FIXED[s]), ("frozen", frozen[s])):
            row[name + "_quarters"] = q
            row[name + "_value4"] = value4(row, q)
        decisions.append(row)
    return decisions, snapshot


def issue(archive, out):
    need(digest(archive) == INPUT, "Changed input archive")
    with ZipFile(archive) as z:
        reports = decode(z)
    results, initial = [], []
    for h in LEADS:
        data, mapping = simulate(reports, h)
        results.extend(data)
        initial.extend(mapping)
    need(len(results) == 3012 and len(initial) == 9 and min(o["n"] for o in initial) > 0, "Scope")
    out.mkdir(parents=True, exist_ok=False)
    dump(out / "policy.csv", results)
    dump(out / "initial.csv", initial)
    seal = {name: digest(out / name) for name in ("policy.csv", "initial.csv")}
    save(out / "seal.json", seal)
    return seal


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archive", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    print(issue(args.archive, args.out))
