"""Build all 4,107 RSGA views, without a verification file. Split only after sealing."""
from argparse import ArgumentParser
from datetime import date, datetime, timedelta
from pathlib import Path

from locked import (
    CURVE, END, FROZEN, HEADER, HERE, HISTORY, KEY, LEADS, OBS, OLDER, PLAN, YEARS,
    index, load, locked, must, read, save, sha, verify, write, yearly_boundary,
)

START = date(2023, 1, 1)
STOP = date(2026, 10, 1)
ONE = timedelta(days=1)
INPUTS = ("documents.csv", "report.csv", "values.csv")


def utc(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def catalog(root):
    docs = {}
    for r in read(locked(root, INPUTS[0])):
        if r["kind"] == "RSGA":
            must(r["doc"] not in docs, "Duplicate RSGA")
            docs[r["doc"]] = r
    reports = index(locked(root, INPUTS[1]), ("doc",))
    must(set(docs) == {k[0] for k in reports}, "Document inventory")
    result, permitted = {}, {}
    for key, d in docs.items():
        a = reports[key,]
        if d["status"] != "ready" or a["status"] != "ready":
            continue
        origin = date.fromisoformat(d["origin"])
        must(str(origin) == a["date"] and d["filename"] == f"{origin:%Y%m%d}RSGA.txt",
             "Mismatched observation date")
        print_time = d["issued_utc"]
        modified = d["archive_utc"]
        must(str(origin)+"T20:00:00Z" <= min(print_time, modified) and print_time.endswith(":00Z"),
             "Impossible source time")
        release = max(print_time[:-3]+"59Z", modified)
        must(release == d["eligible_utc"] == a["release"] and release <= END, "Release mismatch")
        must(origin not in result and int(a["flux"]) > 0, "Origin or invalid observation")
        result[origin] = dict(name=key, release=release, obs=int(a["flux"]), curve={})
        permitted[key] = origin
    for v in read(locked(root, INPUTS[2])):
        if v["doc"] not in permitted or not v["flux"] or int(v["flux"]) <= 0:
            continue
        origin = permitted[v["doc"]]
        t = date.fromisoformat(v["date"])
        k = (t - origin).days
        curve = result[origin]["curve"]
        must(1 <= k <= 3 and int(v["position"]) == k and t not in curve, "Forecast date")
        curve[t] = int(v["flux"])
    must(len(result) == 1363, "Usable copies")
    return result


def construct(reports, target, lead):
    t = datetime.combine(target, datetime.min.time()) + timedelta(hours=20)
    deadline = t - timedelta(hours=lead)
    origin = deadline.date()
    stop = utc(deadline)
    days = (target - origin).days
    must(deadline.hour == 23 and 1 <= days <= 3, "Deadline")

    def take(d):
        doc = reports.get(d)
        if doc and doc["release"] <= stop:
            must(d <= origin < target, "Input time")
            return doc
        return None

    today = take(origin)
    pair = bool(today and target in today["curve"])
    slots = {f"lag{i}": (origin - i*ONE, None) for i in range(1, 8)}
    slots.update({f"rot{i}": (target - i*ONE, None) for i in (27, 54)})
    slots.update({f"old{i}": (origin - i*ONE, target) for i in (1, 2)})
    others = [origin+i*ONE for i in range(1, 4) if i != days]
    slots.update({s: (origin, d) for s, d in zip(CURVE, others, strict=True)})
    must(tuple(slots) == HISTORY + OLDER + CURVE, "Input order")

    backup = next((doc for i in range(1, 8) if (doc := take(origin - i*ONE))), None)
    current = today if pair else backup
    x = current["obs"] if current else 100
    step = today["curve"][target] - x if pair else 0
    supplied = {"current": current}
    values = {}
    for key, (d, horizon) in slots.items():
        doc = take(d)
        value = None
        if doc:
            value = doc["obs"] if horizon is None else doc["curve"].get(horizon)
        values[key] = 0 if value is None else value-x
        values[key+"_absent"] = int(value is None)
        supplied[key] = doc if value is not None else None
        if key in OLDER and value is not None:
            must(d < origin and 1 < (target-d).days <= 3, "Older prediction")
    used = [r["release"] for r in supplied.values() if r]
    k = dict(target_utc=utc(t), lead=lead, decision_utc=stop)
    trace = dict(k)
    for slot, doc in supplied.items():
        trace[slot] = doc["name"] if doc else ""
        trace[slot+"_at"] = doc["release"] if doc else ""
    row = dict(k, latest_release=max(used, default=""), pair=int(pair), x=x, step=step, **values)
    must(tuple(row) == HEADER and row["latest_release"] <= stop, "View")
    return row, trace


def enumerate_rows(root):
    reports = catalog(root)
    return [construct(reports, START+i*ONE, h)
            for i in range((STOP-START).days) for h in LEADS]


def prepare(root, out):
    rows, traces = zip(*enumerate_rows(root))
    out.mkdir(parents=True, exist_ok=False)
    count = write(out/"menu.csv", rows)
    must(count == write(out/"sources.csv", traces) == 4107, "Schedule")
    receipt = dict(program=sha(Path(__file__)), protocol=PLAN, sources={x: FROZEN[x] for x in INPUTS},
                   menu=sha(out/"menu.csv"), trace=sha(out/"sources.csv"), n=count)
    save(out/"supply.json", receipt)
    print("Menu", count, receipt["menu"])


def verify_menu(root, folder):
    proof = load(folder/"supply.json")
    must(proof["protocol"] == PLAN and proof["program"] == sha(Path(__file__)), "Study")
    must(proof["sources"] == {x: FROZEN[x] for x in INPUTS}, "Menu inputs")
    rows = list(read(verify(folder/"menu.csv", proof["menu"])))
    traces = read(verify(folder/"sources.csv", proof["trace"]))
    must(len(rows) == proof["n"] == 4107, "Menu length")
    for v, tr, (u, src) in zip(rows, traces, enumerate_rows(root), strict=True):
        must(v == {k: str(d) for k, d in u.items()}, "Menu not reproducible")
        must(tr == {k: str(d) for k, d in src.items()}, "Trace not reproducible")
    return rows


def labels(root):
    result = {}
    for d in read(locked(root, "daily.csv")):
        if d["primary"] != "1" or d["date"] < str(START):
            continue
        when = d["date"]+"T20:00:00Z"
        stamp = max(d["issue_upper_utc"], d["modified_utc"])
        must(when < stamp == d["eligible_utc"] <= END, "DSD clock")
        must(when not in result and int(d["flux"]) > 0, "DSD coverage")
        result[when] = {OBS[0]: stamp, OBS[1]: d["flux"]}
    must(len(result) == 1369, "Labels")
    return result


def split(root, menu, out):
    rows = verify_menu(root, menu)
    truth = labels(root)
    out.mkdir(parents=True, exist_ok=False)
    manifest = {}
    for year in YEARS:
        cut = yearly_boundary(year)
        for h in LEADS:
            tag = f"{year}-{h}"
            dest = out/tag
            dest.mkdir()
            train, test = [], []
            eligible = 0
            for r in rows:
                if r["lead"] != str(h):
                    continue
                t = r["target_utc"]
                if t[:4] == str(year):
                    must(r["decision_utc"] > cut, "Late training")
                    test.append(r)
                elif t < cut and truth[t]["label_release"] < cut:
                    must(r["decision_utc"] < t and t < truth[t]["label_release"], "Source")
                    eligible += 1
                    if r["pair"] == "1":
                        train.append({**r, **truth[t]})
            train_n = write(dest/"train.csv", train)
            test_n = write(dest/"test.csv", test)
            info = dict(year=year, lead=h, cutoff=cut, train=train_n, test=test_n,
                        first=train[0]["target_utc"], last=train[-1]["target_utc"],
                        eligible=eligible, last_label=max(o["label_release"] for o in train),
                        train_sha=sha(dest/"train.csv"), test_sha=sha(dest/"test.csv"))
            save(dest/"fold.json", info)
            manifest[tag] = sha(dest/"fold.json")
            print(tag, "eligible", eligible, "train", train_n, "test", test_n, info["last_label"])
    save(out/"views.json", dict(folds=manifest, source=sha(menu/"supply.json"),
                                dsd=FROZEN["daily.csv"], plan=PLAN))
    print("View lock", sha(out/"views.json"))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["supply", "split"])
    parser.add_argument("menu", type=Path)
    parser.add_argument("--data", type=Path, default=HERE.parent/"radio/data")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.mode == "supply":
        prepare(args.data, args.menu)
    else:
        must(args.out is not None, "Specify --out for split")
        split(args.data, args.menu, args.out)
