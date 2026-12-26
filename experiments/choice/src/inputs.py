"""Rebuild the predictor views from pinned release records. Verification is joined separately."""

import csv
import gzip
import io
import json
import zipfile
from collections import defaultdict
from email.utils import parsedate_to_datetime
from functools import lru_cache
from types import SimpleNamespace

from common import END, HERE, HOUR, ROOT, VALID, day, dt, grid, need, np, read, sha, stamp
from spacewx.paired.models import pack

KIT = ROOT / "kits/SpaceWx-Bench-Decisions.zip"


@lru_cache(None)
def kit():
    need(
        sha(KIT) == "dfa2e784c7f0e8159a456201cf639d88fcb2bd4a70d1b611d8038a3557065c10",
        "input archive",
    )
    return zipfile.ZipFile(KIT)


@lru_cache(None)
def rows(name):
    b = kit().read(name)
    if name.endswith(".gz"):
        b = gzip.decompress(b)
    return list(csv.DictReader(io.StringIO(b.decode()), strict=True))


@lru_cache(None)
def records(clock):
    by = defaultdict(list)
    if clock in ("oct", "duplicate"):
        data = read(HERE / "data/updates.csv")
        if clock == "duplicate":
            data += read(HERE / "data/duplicate.csv")
    else:
        need(clock in ("header", "modified", "wmo"), "clock")
        data = rows("experiments/kp/data/updates.csv") + rows(
            "experiments/kp/data-2026/updates.csv"
        )
    if clock == "wmo":
        for r in rows("experiments/kp/wire.csv"):
            if r["state"] != "chosen":
                continue
            s = r["scheduled_utc"]
            for ahead in (1, 2):
                for hour in range(0, 24, 3):
                    x = r[f"day{ahead}_h{hour:02d}"]
                    t = stamp(day(s[:10]) + (24 * ahead + hour) * HOUR)
                    if x:
                        by[t].append((s, r["issued_utc"], r["wmo_utc"], int(x), r["member"]))
    else:
        for r in data:
            if r["kp_thirds"]:
                by[r["target_utc"]].append(
                    (
                        r["scheduled_utc"],
                        r["issued_utc"],
                        r["modified_utc"],
                        int(r["kp_thirds"]),
                        r["file"],
                    )
                )
    for t, opts in by.items():
        need(len({s for s, *_ in opts}) == len(opts) <= 4, "one version per slot")
        opts.sort(reverse=True)
        need(
            all(0 <= x <= 27 and s and p and m and k and m <= END for s, p, m, x, k in opts),
            "metadata",
        )
    return by


@lru_cache(None)
def native(held):
    if held:
        b = rows("reference/forecasts/replication/base.csv.gz")
        return {
            (r["target_utc"], int(r["lead"])): float(r["native"])
            for r in b
            if r["fit_year"] == "2025"
        }
    p = pack("header")
    a = {(r["target_utc"], int(r["lead"])): float(r["native"]) for r in p["train"]}
    a.update({(t, h): v for _, t, h, v, _ in p["cases"]})
    return a


@lru_cache(None)
def prior_issues(clock):
    return {(t, h): [o[-1] for o in opts] for _, t, h, _, opts in pack(clock)["cases"]}


def training_grid(family):
    a = day("2023-01-03")
    b = day("2024-01-01" if family == "fixed" else "2025-01-01")
    return [stamp(a + 3 * j * HOUR) for j in range((b - a).days * 8)]


def view(family, period, clock="header", held=False):
    if family == "fixed" and period == "year26" and clock == "header":
        held = True  # Keep the pre-test risk fit for the second window as well.
    # The same targets are present at each lead. Sorting is lead, then UTC target.
    portable = family == "portable"
    validation = VALID[family] == family + "-" + period
    training = period == "train"
    stop = None
    if training or validation:
        freeze_year = 2024 + (family != "fixed") + int(validation)
        stop = str(freeze_year) + "-02-01T00:00:00Z"
    targets = training_grid(family) if training else grid(period)
    rec = records("oct" if period == "oct" and clock == "header" else clock)
    info = {}
    links = []
    x = []
    p = []
    issues = []
    changed = empty = 0
    for h in (24, 48):
        for t in targets:
            when = stamp(dt(t) - h * HOUR)
            eligible = [
                v
                for v in rec[t]
                if max(v[0], v[1]) <= when and (clock in ("header", "duplicate") or v[2] <= when)
            ]
            opts = [v for v in eligible if not stop or v[2] < stop]
            if stop and opts[:1] != eligible[:1]:
                changed += 1
                empty += int(not opts)
            if period not in ("train", "valid24", "oct"):
                need([v[4] for v in opts] == prior_issues(clock)[t, h], "past eligibility")
            b = 0.0 if portable else native(held)[t, h]
            if not portable:
                need(0 <= b <= 1, "native")
            p.append(b)
            issues.append(when)
            links.append([r[4] for r in opts])
            states = []
            for s, printed, second, v, k in opts:
                need(info.setdefault(k, (s, printed, second)) == (s, printed, second), "reused ID")
                a = (dt(when) - dt(s)).total_seconds() / 3600 if portable else log_odds(b)
                states.append((a, v / 3))
            x.append(states)
    files = sorted(info, key=lambda k: info[k][0])
    slots = [info[k][0] for k in files]
    need(len(set(slots)) == len(files), "slot collision")
    index = {k: i for i, k in enumerate(files)}
    ids = np.full((len(x), 4), -1, "i4")
    features = np.zeros((len(x), 4, 2))
    for i, opts in enumerate(links):
        if opts:
            ids[i, : len(opts)] = [index[k] for k in opts]
            features[i, : len(opts)] = x[i]
    return SimpleNamespace(
        files=np.array(files),
        slots=np.array(slots),
        evidence=np.array([info[k] for k in files]),
        issue=np.array(issues),
        ids=ids,
        x=features,
        target=np.array(targets),
        native=np.array(p),
        changed=changed,
        empty=empty,
        stop=stop,
        period=period,
        clock=clock,
        portable=portable,
    )


def log_odds(v):
    q = np.clip(v, 1.0e-6, 1 - 1.0e-6)
    return np.log(q / (1 - q))


def historical_labels(d):
    need(d.stop and d.period != "oct", "not a training or validation grid")
    meta = json.loads(kit().read("experiments/kp/sources.json"))["modified"]
    for year in set(t[:4] for t in d.target):
        need(stamp(parsedate_to_datetime(meta["Kp_def" + year + ".wdc"])) < d.stop, "late labels")
    table = {
        r["target_utc"]: int(r["kp_thirds"])
        for r in rows("experiments/kp/data/observations.csv")
        if r["target_utc"] < d.stop
    }
    return np.array([table[t] for t in d.target])


def evaluation_labels(target):
    if target[0] >= "2026-10":
        a = read(HERE / "data/labels.csv")
    else:
        a = rows("experiments/kp/data/observations.csv") + rows(
            "experiments/kp/data-2026/observations.csv"
        )
    index = {r["target_utc"]: int(r["kp_thirds"]) for r in a}
    return np.array([index[t] for t in target])


def configs(family):
    yield VALID[family].split("-")[1], "header", False
    if family == "fixed":
        for p in ["year25", "year26"]:
            for c in ["header", "modified", "wmo"]:
                yield p, c, False
        yield "later", "header", False
        yield "year26", "header", True
    else:
        yield "later", "header", False
        if family == "portable":
            yield "oct", "header", False
            yield "oct", "duplicate", False


def key(family, period, clock="header", held=False):
    return (
        family
        + "-"
        + period
        + ("-" + clock if clock != "header" else "")
        + ("-held" if held else "")
    )
