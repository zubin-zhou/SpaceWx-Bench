"""Independent reader for D5. No code from the bulletin, catalog or scoring programs."""

import argparse
from collections import Counter
import csv
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parent
KP = ROOT.parent / "kp"
DAY = timedelta(days=1)
ZERO = date(2023, 1, 1)
STOP = date(2026, 10, 1)
DATE = [(ZERO + i * DAY).isoformat() for i in range((STOP - ZERO).days)]
UNIT = "T00:00:00Z"
FILES = "0920d9749a1978e51c239e0aadd6994f75839498420097496180ea32f09d0352"
MODES = {"wmo_5": 5, "wmo_0": 0, "wmo_1": 1, "wmo_60": 60, "header": 0, "modified_5": 5}
PAIRS = [(0, 1), (1, 2), (2, 3), (0, 3)]
CHECKS = 0


def need(ok, why):
    if not ok:
        raise ValueError(why)


def identity(f):
    return sha256(f.read_bytes()).hexdigest()


def rows(f):
    with f.open(encoding="utf-8", newline="") as g:
        return list(csv.DictReader(g, strict=True))


def index(entries, keys):
    out = {tuple(row[k] for k in keys): row for row in entries}
    need(len(out) == len(entries), "Duplicate " + str(keys))
    return out


def check(row, **kw):
    global CHECKS
    for key, v in kw.items():
        s = row[key]
        ok = (
            s == "" if v is None else bool(s) and isclose(float(s), v, abs_tol=2e-11, rel_tol=2e-10)
        )
        need(ok, (key, v, s, str(row)[:130]))
        CHECKS += 1


def parse_utc(t):
    return datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ")


def at(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def verify_raw(src):
    spec = json.loads((ROOT / "sources.json").read_bytes())
    events = []
    edits = []
    for k, val in spec.items():
        if "missing" in val:
            continue
        f = src / k
        need(
            identity(f) == val["sha256"]
            and f.stat().st_size == val["bytes"]
            and val["modified"] <= "2026-12-13T15:09:54Z",
            "Data version",
        )
        if k.endswith("csv"):
            with f.open(encoding="utf8", newline="") as g:
                reader = csv.reader(g)
                names = next(reader)
                need(names[4] == "xrsb_irrad" and names[20] == "peak_saturated", "Columns")
                for row in reader:
                    if row[0][:10] not in DATE:
                        continue
                    need(row[20] == "0", "Saturated peak")
                    events.append(
                        [
                            row[3],
                            row[1].replace(" ", "T") + "Z",
                            row[0].replace(" ", "T") + "Z",
                            *row[4:7],
                            str(int(bool(row[2]))),
                        ]
                    )
        else:
            lines = f.read_text(encoding="ascii").splitlines()
            d = datetime.strptime(k[:8], "%Y%m%d").date()
            need(
                lines[0].split()[-1] == k and lines[2].split()[1:] == d.isoformat().split("-"),
                "Report date",
            )
            for j, line in enumerate(lines, 1):
                if " XRA " not in line:
                    continue
                pre, body = line.split(" XRA ")
                fields = pre.replace("+", " ").split()
                event, begin, peak, _, station, _q = fields
                band, cl = body.split()[:2]
                edits.append([d.isoformat(), str(j), event, station, begin, peak, band, cl])
    need(events == [list(r.values()) for r in rows(ROOT / "data/peaks.csv")], "Raw flare catalog")
    need(
        edits == [list(r.values())[:-1] for r in rows(ROOT / "data/xra.csv")],
        "Edited event projection",
    )
    return len(events) + len(edits)


def labels():
    peaks = rows(ROOT / "data/peaks.csv")
    need(
        len(set(p["flare_id"] for p in peaks)) == len(peaks)
        and all(a["peak_utc"] < b["peak_utc"] for a, b in zip(peaks, peaks[1:])),
        "Event order",
    )
    seen = Counter()
    dated = [Counter() for _ in range(4)]
    for r in peaks:
        a = r["start_utc"]
        b = r["peak_utc"]
        need(a <= b and b[:10] in DATE, "Peak date")
        seen[b[:10]] += 1
        if Decimal(r["xrsb_w_m2"]) >= Decimal("1E-4"):
            dated[0][b[:10]] += 1
            dated[2][a[:10]] += 1
        if r["flare_class"][0] == "X":
            dated[1][b[:10]] += 1
    counts = Counter()
    uncertain = set()
    for r in rows(ROOT / "data/xra.csv"):
        day = r["date"]
        counts[day] += 1
        s, t = r["begin"], r["maximum"]
        ok = (
            s.isdigit()
            and t.isdigit()
            and r["band"] == "1-8A"
            and re.fullmatch(r"[ABCMX]\d+\.\d+", r["class"])
        )
        if not ok:
            uncertain.add(day)
            need(not r["peak_utc"], "Ambiguous event carried a time")
            continue
        d = datetime.strptime(day + t, "%Y-%m-%d%H%M") + DAY * (s > t)
        need(at(d) == r["peak_utc"], "Midnight crossing")
        if r["class"][0] == "X":
            dated[3][d.date().isoformat()] += 1
    gaps = set()
    reports = rows(ROOT / "data/reports.csv")
    need([r["date"] for r in reports] == ["2022-12-31", *DATE], "Report roster")
    source = json.loads((ROOT / "sources.json").read_bytes())
    for r in reports:
        day = r["date"]
        missing = source[day.replace("-", "") + "events.txt"].get("missing")
        state = "missing" if missing else ("uncertain_record" if day in uncertain else "ok")
        need(state == r["status"] and counts[day] == int(r["records"]), "Report status")
        if state != "ok":
            gaps.update([day, (date.fromisoformat(day) + DAY).isoformat()])
    all_obs = rows(ROOT / "data/days.csv")
    need(len(all_obs) == len(DATE), "Coverage")
    matrix = []
    for d, r in zip(DATE, all_obs):
        y = [int(c[d] > 0) for c in dated]
        if d in gaps:
            y[3] = None
        u = int(len(set(y)) > 1)
        need(r["target_utc"] == d + UNIT, "Target key")
        check(
            r,
            flares=seen[d],
            threshold_peaks=dated[0][d],
            flux=y[0],
            code=y[1],
            start=y[2],
            edited=y[3],
            uncertain=u,
        )
        matrix.append(y + [u])
    return np.array(matrix, dtype=float)


def copies(dirs):
    # Locate the radio row by adjacent date cells and the product's numerical row,
    # independently of the extractor's heading search.
    raw = {}
    if dirs:
        path_a, path_b, wire = dirs
        for part in [path_a, path_b]:
            for f in sorted(part.glob("*forecast.txt")):
                value = f.read_bytes()
                need(f.name not in raw or raw[f.name] == value, "Archive boundary conflict")
                raw[f.name] = value
        wanted = {r["sha256"] for r in rows(KP / "wire.csv") if r["state"] == "chosen"}
        for f in sorted(wire.glob("*.zip")):
            with ZipFile(f) as z:
                for entry in z.infolist():
                    need(entry.file_size < 100000, "Large transmission")
                    b = z.read(entry)
                    if sha256(b).hexdigest() in wanted:
                        raw[entry.filename] = b
    ncei = {}
    for directory in ["data", "data-2026"]:
        for r in rows(KP / directory / "updates.csv"):
            if r["file"] and r["issued_utc"]:
                ncei[r["scheduled_utc"]] = (r["file"], r["issued_utc"], r["modified_utc"])
    iem = {
        r["scheduled_utc"]: (r["member"], r["issued_utc"], r["wmo_utc"])
        for r in rows(KP / "wire.csv")
        if r["state"] == "chosen"
    }
    keys = {"iem": iem, "ncei": ncei}
    projections = rows(ROOT / "forecasts.csv")
    need(len(projections) == 8 * len(DATE), "Projection cardinality")
    tables = index(projections, ["target_utc", "archive", "cycle"])
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    data = {}
    for day in DATE:
        target = parse_utc(day + UNIT)
        for archive in keys:
            cases = []
            for j in range(4):
                r = tables[day + UNIT, archive, str(j)]
                slot = (
                    target - timedelta(days=2 - j // 2) + timedelta(hours=12 * (j % 2), minutes=30)
                )
                need(r["scheduled_utc"] == at(slot), "R3 slot")
                if at(slot) not in keys[archive]:
                    need(
                        r["state"] == "absent"
                        and not any(
                            r[k] for k in ["issued_utc", "archive_utc", "message", "r3_pct"]
                        ),
                        "Unscheduled file",
                    )
                    cases.append((slot, None, None, None))
                    continue
                name, issue, stamp = keys[archive][at(slot)]
                need(
                    [r["message"], r["issued_utc"], r["archive_utc"]] == [name, issue, stamp],
                    "Archive mapping",
                )
                need(r["state"] == "ok" and 0 <= int(r["r3_pct"]) <= 100, "R3 numerical domain")
                if dirs:
                    lines = [s.split() for s in raw[name].decode("ascii").splitlines() if s.strip()]
                    where = [
                        i
                        for i, f in enumerate(lines)
                        if f[:3] == ["R3", "or", "greater"]
                        and len(f) == 6
                        and all(x.endswith("%") for x in f[3:])
                    ]
                    need(len(where) == 1, "Ambiguous radio table")
                    i = where[0]
                    keys3 = [slot + j * DAY for j in (0, 1, 2)]
                    head = [elem for z in keys3 for elem in [months[z.month - 1], z.strftime("%d")]]
                    need(lines[i - 2] == head and lines[i - 1][0] == "R1-R2", "Radio dates")
                    need(lines[i][5 - j // 2] == r["r3_pct"] + "%", "Wrong probability")
                cases.append((slot, parse_utc(issue), parse_utc(stamp), int(r["r3_pct"])))
            data[day, archive] = cases
    return data


def route(data, days, clock):
    tag = "iem" if clock.startswith("wmo") else "ncei"
    direct = np.full((len(days), 4), np.nan)
    latest = direct.copy()
    sources = np.full(direct.shape, -1)
    for line, day in enumerate(days):
        events = data[day, tag]
        for j, r in enumerate(events):
            cutoff = r[0] + timedelta(minutes=MODES[clock])
            for k in reversed(range(j + 1)):
                _, printed, evidence, value = events[k]
                if value is None or printed > cutoff or (clock != "header" and evidence > cutoff):
                    continue
                latest[line, j] = value
                sources[line, j] = k
                if j == k:
                    direct[line, j] = value
                break
    return direct, latest, sources


def sampler(days):
    codes = []
    for s in days:
        d = date.fromisoformat(s)
        codes.append((d.year, (d - date(d.year, 1, 1)).days // 28))
    keys = sorted(set(codes))
    ix = np.array([keys.index(k) for k in codes])
    gen = np.random.default_rng(141201)
    v = []
    for year in sorted({k[0] for k in keys}):
        size = sum(k[0] == year for k in keys)
        v.append(gen.multinomial(size, [1 / size] * size, size=10000))
    return ix, np.hstack(v)


def compare(r, old, new, label, design, uncertainty=None, bound=None):
    # Keep probability amounts as integer percentages, divide losses by 10,000 at the end.
    ok = np.isfinite(old + new + label)
    a, b = old[ok].astype(int), new[ok].astype(int)
    y = (label[ok] * 100).astype(int)
    n = len(a)
    changed = a != b
    check(r, n=n, changed=changed.sum(), higher=(b > a).sum(), lower=(b < a).sum())
    if not n:
        need(not r["delta"] and not r["low"] and not r["high"], "Unexpected score")
        if bound:
            check(bound, n=0, minimum=None, maximum=None)
        return
    z = (b - a) * (a + b - 2 * y)
    check(
        r,
        older=((a - y) ** 2).mean() / 10000,
        newer=((b - y) ** 2).mean() / 10000,
        delta=z.mean() / 10000,
        changed_delta=z[changed].mean() / 10000 if changed.any() else None,
        positive=y.sum() / 100,
        improved=(z < 0).sum(),
        worsened=(z > 0).sum(),
        step_squared=((b - a) ** 2).mean() / 10000,
        twice_alignment=(2 * (b - a) * (y - a)).mean() / 10000,
    )
    ix, draw = design
    groups = ix[ok]
    active = len(set(groups[changed]))
    total = np.bincount(groups, z, minlength=draw.shape[1])
    size = np.bincount(groups, minlength=draw.shape[1])
    den = draw @ size
    use = den > 0
    check(r, active_blocks=active, nonempty=use.sum())
    if active >= 2 and use.mean() >= 0.95:
        q = np.percentile((draw @ total)[use] / den[use] / 10000, [2.5, 97.5])
        check(r, low=q[0], high=q[1])
    else:
        check(r, low=None, high=None)
    if (n > size).all():
        d = (z.sum() - total) / (n - size) / 10000
        check(r, delete_min=d.min(), delete_max=d.max())
    if bound:
        uncertain = uncertainty[ok].astype(bool)
        c = np.where(uncertain, (a + b - 100) * (b - a), z).sum()
        width = np.abs(b - a)[uncertain].sum() * 100
        check(
            bound,
            n=n,
            ambiguous=uncertain.sum(),
            active=(uncertain & changed).sum(),
            minimum=(c - width) / n / 10000,
            maximum=(c + width) / n / 10000,
        )


def metrics(r, p, y):
    ok = np.isfinite(p + y)
    check(r, n=ok.sum())
    if not ok.any():
        return
    x = p[ok].astype(int)
    y = y[ok]
    v = x / 100
    loss = -np.log(np.clip(np.where(y == 1, v, 1 - v), 1e-6, 1 - 1e-6)).mean()
    positives = y.sum()
    ap = sum(y[x == k].sum() * y[x >= k].mean() for k in set(x)) / positives if positives else None
    check(
        r,
        positive=positives,
        mean=v.mean(),
        rate=y.mean(),
        brier=((v - y) ** 2).mean(),
        log_loss=loss,
        average_precision=ap,
    )


def kp_delta(data, days):
    files = {r["scheduled_utc"]: r for r in rows(KP / "wire.csv") if r["state"] == "chosen"}
    observed = {
        r["target_utc"]: int(r["kp_thirds"])
        for k in ["data", "data-2026"]
        for r in rows(KP / k / "observations.csv")
    }
    result = np.zeros((len(days), 4), int)
    for i, d in enumerate(days):
        issues = data[d, "iem"]
        for j in range(4):
            deadline = issues[j][0] + timedelta(minutes=5)
            choices = [r[0] for r in issues if r[1] and max(r[:3]) <= deadline]
            for hour in range(0, 24, 3):
                f = 6
                if choices:
                    slot = max(choices)
                    lead = (date.fromisoformat(d) - slot.date()).days
                    f = int(files[at(slot)][f"day{lead}_h{hour:02}"])
                result[i, j] += abs(observed[f"{d}T{hour:02}:00:00Z"] - f)
    return result


def main(args):
    spec = ROOT / "panel.json"
    need(identity(spec) == FILES, "Panel integrity")
    for k, v in json.loads(spec.read_bytes()).items():
        need(identity(ROOT / k) == v, k)
    n = verify_raw(args.raw) if args.raw else 0
    obs = labels()
    data = copies(args.bulletins)
    keys = ["period", "clock", "backup"]
    edges = keys + ["old", "new"]
    service = keys + ["cycle"]

    def table(name, fields):
        return index(rows(args.tables / (name + ".csv")), fields)

    scores = table("scores", service)
    changes = table("changes", edges)
    alt = table("verification", edges + ["label"])
    bounds = table("bounds", edges)
    coverage = table("coverage", ["period", "clock", "cycle"])
    overlap = table("overlap", ["period", "cycle"])
    alerts = table("alerts", service + ["threshold"])
    bins = table("calibration", service + ["low"])
    joint = table("joint", ["period", "old", "new", "kp_delta_sign", "brier_delta_sign"])
    for period, part in [("2023-25", slice(None, 1096)), ("2026", slice(1096, None))]:
        days = DATE[part]
        design = sampler(days)
        y = obs[part, 0]
        kploss = kp_delta(data, days)
        for k in range(4):
            values = [(data[d, "ncei"][k][-1], data[d, "iem"][k][-1]) for d in days]
            paired = [p for p in values if None not in p]
            check(
                overlap.pop((period, str(k))),
                days=len(y),
                both=len(paired),
                different=sum(a != b for a, b in paired),
                ncei=sum(a is not None for a, b in values),
                iem=sum(b is not None for a, b in values),
            )
        for val in [5, 0, 10]:
            metrics(scores.pop((period, "constant", str(val / 100), "-1")), np.full(len(y), val), y)
        for clock in MODES:
            direct, final, sources = route(data, days, clock)
            for k in range(4):
                ix = sources[:, k]
                check(
                    coverage.pop((period, clock, str(k))),
                    days=len(y),
                    direct=(ix == k).sum(),
                    default=(ix == -1).sum(),
                    back=((ix >= 0) & (ix < k)).sum(),
                )
            for fallback in [-1, 0, 5, 10]:
                tag = (period, clock, "direct" if fallback < 0 else str(fallback / 100))
                v = direct if fallback < 0 else np.nan_to_num(final, nan=fallback)
                for k in range(4):
                    key = (*tag, str(k))
                    p = v[:, k]
                    metrics(scores.pop(key), p, y)
                    for t in (5, 10, 20, 50):
                        take = p >= t
                        ok = np.isfinite(p)
                        check(
                            alerts.pop((*key, str(t / 100))),
                            n=ok.sum(),
                            hits=(take & (y == 1)).sum(),
                            misses=(~take & ok & (y == 1)).sum(),
                            false_alarms=(take & (y == 0)).sum(),
                            correct_negatives=(~take & ok & (y == 0)).sum(),
                        )
                    levels = [0, 1, 2.5, 5, 10, 20, 40, 60, 80, 101]
                    for low, high in zip(levels, levels[1:]):
                        ix = (p >= low) & (p < high)
                        check(
                            bins.pop((*key, f"{low / 100:g}")),
                            n=ix.sum(),
                            probability=p[ix].mean() / 100 if ix.any() else None,
                            frequency=y[ix].mean() if ix.any() else None,
                            high=min(1, high / 100),
                        )
                for i, j in PAIRS:
                    key = (*tag, str(i), str(j))
                    r = changes.pop(key)
                    x, z = v[:, i], v[:, j]
                    check(
                        r,
                        source_changes=(
                            np.isfinite(x + z) & (sources[:, i] != sources[:, j])
                        ).sum(),
                    )
                    compare(r, x, z, y, design, obs[part, 4], bounds.pop(key))
                    for u, name in enumerate(["code", "start", "edited"], 1):
                        compare(alt.pop((*key, name)), x, z, obs[part, u], design)
                    if fallback == 5 and clock == "wmo_5":
                        for a in (-1, 0, 1):
                            for b in (-1, 0, 1):
                                keep = (np.sign(kploss[:, j] - kploss[:, i]) == a) & (
                                    np.sign((z - x) * (z + x - 200 * y)) == b
                                )
                                check(
                                    joint.pop((period, str(i), str(j), str(a), str(b))),
                                    days=keep.sum(),
                                    positive=y[keep].sum(),
                                )
    for table_ in (scores, changes, alt, bounds, coverage, overlap, alerts, bins, joint):
        need(not table_, "Unexpected row")
    print(
        json.dumps(
            dict(
                status="passed",
                catalog_days=len(DATE),
                peak_days=int(obs[:, 0].sum()),
                uncertain=int(obs[:, 4].sum()),
                alternative_agreement=int(np.sum(obs[:, 0] == obs[:, 3])),
                forecast_slots=len(DATE) * 8,
                raw_events=n,
                raw_forecasts=bool(args.bulletins),
                numeric_checks=CHECKS,
                checks="Integer Brier differences, clocks, bounds, 28-day resampling, joint signs, calibration and decisions",
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("tables", type=Path)
    a.add_argument("--raw", type=Path)
    a.add_argument("--bulletins", nargs=3, type=Path, metavar=("NCEI", "LATER", "IEM"))
    with threadpool_limits(limits=1):
        main(a.parse_args())
