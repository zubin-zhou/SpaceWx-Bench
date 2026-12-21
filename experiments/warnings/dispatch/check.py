"""Check the Ap study without importing its routing or scoring implementations.

Independently read provider fields. Verify clock precedence, the complete grid,
the service effects and uncertainty checks. No forecasts or observations leave
the reconstruction folder. Only aggregate discrepancies are reported.
"""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, datetime, timedelta, timezone
from email.parser import BytesHeaderParser
from email.utils import parsedate_to_datetime
import gzip
from hashlib import sha256
import itertools
import json
from math import isclose
from pathlib import Path
import re
from zipfile import ZipFile
import numpy as np

START, STOP = date(2009, 12, 31), date(2026, 9, 30)
DAY = timedelta(days=1)
UTC = timezone.utc
SPAN = {
    "early": (date(2010, 1, 3), date(2023, 1, 1)),
    "middle": (date(2023, 1, 1), date(2026, 1, 1)),
    "late": (date(2026, 1, 1), STOP + DAY),
}
FIELDS = ["au", "us", "alt"]
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def need(ok, note):
    if not ok:
        raise ValueError(note)


def dig(b):
    return sha256(b).hexdigest()


def reader(file):
    with file.open("r", encoding="utf8", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def stamp(t):
    return t.isoformat().replace("+00:00", "Z") if t else ""


def time(s):
    return datetime.fromisoformat(s[:-1] + "+00:00") if s else None


def dd(s):
    t = s.split()
    return date(int(t[-1]), MONTHS.index(t[1][:3].title()) + 1, int(t[0]))


def when(day, value):
    return datetime(day.year, day.month, day.day, int(value[:2]), int(value[-2:]), tzinfo=UTC)


def parse_letter(item):
    headers = BytesHeaderParser().parsebytes(item)
    sub = " ".join(headers["Subject"].split())
    if re.search(r"correct|amend|reissu", sub, re.I):
        return None
    # Parse the report time from the body. A later or earlier month in the
    # list server download does not determine the nominal issue date.
    text = item.decode("ascii", "replace")
    first = re.search(r"(?im)^ISSUED AT (\d\d)/(\d{4})Z ([a-z]+) (\d{4})", text)
    second = re.search(r"(?im)^ISSUED AT (\d{4})UT/(\d+) ([a-z]+) (\d{4})", text)
    if bool(first) == bool(second):
        return None
    if first:
        d, hm, m, y = first.groups()
    else:
        hm, d, m, y = second.groups()
    day = dd(" ".join([d, m, y]))
    if not START <= day < STOP or hm < "2000":
        return None
    subject = re.search(r"Report - (\d+ [a-zA-Z]+ \d\d)\b", sub)
    if subject:
        digits = subject[1].split()
        if day != dd(" ".join(digits[:2] + ["20" + digits[-1]])):
            return None
    if not headers["Date"] or not headers["Message-ID"]:
        return None
    t = parsedate_to_datetime(headers["Date"])
    if t.tzinfo is None:
        return None
    t = t.astimezone(UTC)
    if t < when(day, "2000") or t >= when(day + 2 * DAY, "0000"):
        return None
    mid = headers["Message-ID"].strip("<>").split("@")[0].split(".")[0]
    extra = (
        datetime.strptime(mid, "%Y%m%d%H%M%S").replace(tzinfo=UTC)
        if len(mid) == 14 and mid.isdigit()
        else None
    )
    if extra and abs((extra - t).total_seconds()) > 120:
        return None
    declared = None
    if "issued " in sub.lower():
        match = re.search(r"issued (\d{4}) UT on (\d+ [a-zA-Z]+ \d{4})", sub, re.I)
        if not match:
            return None
        declared = when(dd(match[2]), match[1])
    parts = text.split("2B. MAGNETIC FORECAST")
    if len(parts) != 2:
        return None
    bulletin = parts[1].split("COMMENT")[0].split("3A.")[0]
    forecasts = []
    for j in [1, 2, 3]:
        target = day + j * DAY
        hits = re.findall(
            r"(?im)^\s*0?"
            + str(target.day)
            + r"\s+"
            + MONTHS[target.month - 1]
            + r"\s+(\d{1,3})\b",
            bulletin,
        )
        need(len(hits) == 1, "Unexpected dispatch cell " + str(day))
        forecasts.append(int(hits[0]))
    issue = when(day, hm)
    return day, max(issue, t, extra or t, declared or t), forecasts, [issue, t, extra, declared]


def mail(left, right):
    by_date = defaultdict(list)
    newer = json.loads((right / "index.json").read_bytes())
    hist = json.loads(Path(__file__).with_name("history.json").read_bytes())["mail"]
    records = 0
    with ZipFile(right / "later.zip") as z:
        monthly = {p: (left / p).read_bytes() for p in hist}
        monthly.update({n: z.read(n) for n in z.namelist() if n.endswith(".gz")})
    for n, payload in sorted(monthly.items()):
        h = hist[n] if n in hist else newer[n]["sha256"]
        need(dig(payload) == h, "Mail hash")
        for raw in gzip.decompress(payload).split(b"\nFrom "):
            records += 1
            r = parse_letter(raw.split(b"\n", 1)[1])
            if r:
                by_date[r[0]].append(r)
    selected = {}
    for t, v in by_date.items():
        q = min(v, key=lambda x: x[1])
        need(all(z[2] == q[2] for z in v if z[1] == q[1]), "Ambiguous dispatch")
        selected[t] = q
    return selected, records


def us_report(p, raw):
    t = datetime.strptime(p[:8], "%Y%m%d").date()
    daypre = "daypre" in p
    txt = raw.decode("ascii", "replace").splitlines()
    if any(
        re.search(r"\b(correction|corrected|reissued|amended)\b", z, re.I)
        for z in txt
        if z.startswith((":", "#", "SDF "))
    ):
        return None
    headers = [z.split() for z in txt if z.startswith(":Issued:")]
    if len(headers) != 1 or len(headers[0]) != 6:
        return None
    tag, y, m, d, clock, utc = headers[0]
    if dd(f"{d} {m} {y}") != t or utc != "UTC":
        return None
    dates = [t + q * DAY for q in (1, 2, 3)]
    if daypre:
        days = next(z.split()[1:] for z in txt if z.startswith(":Prediction_dates:"))
        needs = [dd(f"{days[j + 2]} {days[j + 1]} {days[j]}") for j in (0, 3, 6)]
        need(needs == dates, "Daypre target")
        val = list(map(int, next(z for z in txt if z.startswith("A_Planetary")).split()[1:]))
    else:
        values = [z for z in txt if z.lower().startswith("predicted") and "afr" in z.lower()]
        if len(values) != 1:
            return None
        fields = re.findall(r"(\d{1,2})\s+([a-z]{3})\b", values[0], re.I)
        if [(int(i), month.title()) for i, month in fields] != [
            (d.day, MONTHS[d.month - 1]) for d in dates[::2]
        ]:
            return None
        val = [int(x) for x in re.findall(r"\d+\s*/\s*(\d+)", values[0])]
    if len(val) != 3 or max(val) > 400:
        return None
    return when(t, clock), val


def verify_raw(left, right, local):
    selected, n = mail(left, right)
    old = {}
    with ZipFile(left / "rsga.zip") as z:
        for f in z.namelist():
            k = Path(f).name
            old[k] = us_report(k, z.read(f))
    fresh = {}
    items = json.loads((right / "index.json").read_bytes())
    with ZipFile(right / "later.zip") as z:
        for k in z.namelist():
            if not k.endswith(".txt"):
                continue
            payload = z.read(k)
            need(dig(payload) == items[k]["sha256"], "Report hash")
            fresh[k] = us_report(k, payload)
    for (t, j), row in local.items():
        d = t - j * DAY
        need(str(d) == row["nominal"], "Issue day")
        if d in selected:
            _, s, v, meta = selected[d]
            need(
                [stamp(z) for z in [s, *meta]]
                == [
                    row[k] for k in ["au_stamp", "au_issue", "au_mail", "au_id_time", "au_subject"]
                ],
                "Report clock " + str(d),
            )
            need(str(v[j - 1]) == row["au"], "Australian value")
        else:
            need(not row["au"] and not row["au_stamp"], "No Australian issue " + str(d))
        for name, field in [("RSGA", "us"), ("daypre", "alt")]:
            k = d.strftime("%Y%m%d") + name + ".txt"
            before = t.year < 2023
            rec = (old if before else fresh).get(k)
            if rec:
                need(
                    row[field + "_stamp"] == stamp(rec[0]) and row[field] == str(rec[1][j - 1]),
                    "US cell " + k,
                )
                if not before:
                    need(
                        stamp(parsedate_to_datetime(items[k]["modified"])) == row[field + "_copy"],
                        "US modified",
                    )
            else:
                need(not row[field] and not row[field + "_stamp"], "Disputed US issue " + k)
    return dict(monthly_messages=n, selected_issues=len(selected), verified_cells=len(local) * 3)


def labels(folder):
    answer = {}
    for y in range(2010, 2027):
        for row in (folder / f"Kp_def{y}.wdc").read_text(encoding="ascii").splitlines():
            if not row or row.startswith("#"):
                continue
            date0 = date(y, int(row[2:4]), int(row[4:6]))
            if date0 > STOP:
                continue
            need(date0 not in answer, "WDC collision")
            k = [int(row[12 + 2 * i : 14 + 2 * i]) for i in range(8)]
            answer[date0] = int(row[55:58]), max(k) >= 50
    return answer


def revisit(folder):
    local = {}
    for r in reader(folder / "issues.csv"):
        key = date.fromisoformat(r["target"]), int(r["days"])
        need(key not in local, "Repeated issue")
        local[key] = r
    need(len(local) == 18345, "Calendar coverage")
    panels = {}
    for r in reader(folder / "decisions.csv"):
        part = r["period"]
        day = date.fromisoformat(r["target"])
        j = int(r["days"])
        when = r["deadline"]
        clock = r["clock"]
        start, end = SPAN[part]
        need(
            start <= day < end and when in {"2345", "0000"} and clock in {"printed", "both"},
            "Decision key",
        )
        d = day - j * DAY
        decision = when_utc(d, when)
        need(r["decision_utc"] == stamp(decision), "Deadline")
        row = []
        for prod in FIELDS:
            fresh = prior = age = ""
            for lead in range(3, j - 1, -1):
                candidate = local[day, lead]
                if not candidate[prod]:
                    continue
                ready = time(candidate[prod + "_stamp"])
                if clock == "both" and prod != "au":
                    ready = max(ready, time(candidate[prod + "_copy"]))
                if ready > decision or (ready == decision and when == "0000"):
                    continue
                if lead == j:
                    fresh = candidate[prod]
                else:
                    prior, age = candidate[prod], str(lead)
            need(
                [fresh, prior, age] == [r[prod + s] for s in ["_current", "_previous", "_age"]],
                "Reconstructed source",
            )
            row.extend([float(x) if x else np.nan for x in (fresh, prior)])
        key = (part, j, clock, when)
        if key not in panels:
            panels[key] = {}
        need(day not in panels[key], "Repeated result")
        panels[key][day] = row
    need(len(panels) == 30 and sum(map(len, panels.values())) == 44904, "Decision roster")
    return local, panels


def when_utc(d, key):
    return when(d + DAY, "0000") if key == "0000" else when(d, key)


def fields(r, **v):
    for k, t in v.items():
        if t is None or np.isnan(t):
            ok = r[k] == ""
        elif isinstance(t, (int, np.integer)):
            ok = r[k] == str(t)
        else:
            ok = isclose(float(r[k]), t, abs_tol=1.0e-10, rel_tol=1.0e-11)
        need(ok, "Value " + k + " " + str(r[k]) + " vs " + str(t))


def plan_for(dates):
    keys = [(d.year, (d - date(d.year, 1, 1)).days // 28) for d in dates]
    numbers = sorted(set(keys))
    ranks = {k: i for i, k in enumerate(numbers)}
    code = np.array([ranks[key] for key in keys])
    generator = np.random.Generator(np.random.PCG64(142698))
    all_weights = []
    for n in Counter(y for y, _ in numbers).values():
        all_weights.append(generator.multinomial(n, np.full(n, 1 / n), size=10000))
    return code, np.column_stack(all_weights).astype(float)


def verify_service(r, y, cur, prior, fallback, mask, design):
    a = np.where(np.isfinite(cur), cur, fallback)
    b = np.where(np.isfinite(cur), cur, np.where(np.isfinite(prior), prior, fallback))
    aa = np.abs(a[mask] - y[mask]).astype(np.int64)
    bb = np.abs(b[mask] - y[mask]).astype(np.int64)
    bn = np.isfinite(prior) & np.isnan(cur) & mask
    changed = (a != b) & mask
    code, w = design
    active = len(set(code[changed]))
    n = len(aa)
    x = int(np.dot(aa, aa))
    z = int(np.dot(bb, bb))
    delta = bb - aa
    fields(
        r,
        n=n,
        reused=bn.sum(),
        changed=changed.sum(),
        active=active,
        blocks=w.shape[1],
        better=(delta < 0).sum(),
        worse=(delta > 0).sum(),
        tied=changed.sum() - np.count_nonzero(delta),
        net_absolute=delta.sum(),
        net_squares=z - x,
    )
    if not n:
        fields(r, rmse_difference=None, mae_difference=None, lower=None, upper=None, nonempty=0)
        return
    point = (np.sqrt(z) - np.sqrt(x)) / np.sqrt(n)
    fields(
        r,
        rmse_immediate=np.sqrt(x / n),
        rmse_reuse=np.sqrt(z / n),
        rmse_difference=point,
        mae_immediate=aa.mean(),
        mae_reuse=bb.mean(),
        mae_difference=delta.mean(),
    )
    k = w.shape[1]
    ix = code[mask]
    count = np.bincount(ix, minlength=k)
    errors = np.zeros((k, 3))
    np.add.at(errors, ix, np.column_stack([aa * aa, bb * bb, delta]))
    drop = count < n
    if drop.any():
        without = (np.sqrt(z - errors[drop, 1]) - np.sqrt(x - errors[drop, 0])) / np.sqrt(
            n - count[drop]
        )
        fields(r, delete_min=without.min(), delete_max=without.max())
    else:
        fields(r, delete_min=None, delete_max=None)
    if n > 1:
        one = (np.sqrt(z - bb * bb) - np.sqrt(x - aa * aa)) / np.sqrt(n - 1)
        fields(
            r,
            delete_day_min=one.min(),
            delete_day_max=one.max(),
            max_day_shift=np.abs(one - point).max(),
        )
        need(
            any(
                isclose(float(r["most_influential_removal"]), t, abs_tol=1.0e-10, rel_tol=1.0e-11)
                for t in (one.min(), one.max())
            ),
            "Extreme deletion",
        )
    denominator = w @ count
    good = denominator > 0
    fields(r, nonempty=good.sum())
    if changed.sum() < 5 or active < 3 or good.sum() < 9500:
        fields(r, lower=None, upper=None, mae_low=None, mae_high=None)
        return
    u, v, m = (w @ errors)[good].T
    ci = np.percentile((np.sqrt(v) - np.sqrt(u)) / np.sqrt(denominator[good]), [2.5, 97.5])
    abs_ci = np.percentile(m / denominator[good], [2.5, 97.5])
    fields(r, lower=ci[0], upper=ci[1], mae_low=abs_ci[0], mae_high=abs_ci[1])


def verify_delay(r, dates, arrays, y):
    # Evaluate both possible arrival states of each file directly.
    # For small ambiguity sets also enumerate every full joint configuration.
    latest = 1 if r["horizons"] == "24" else 2
    joint = defaultdict(lambda: [0, 0])
    flexible = Counter()
    n_ambiguous = 0
    edges = []
    for lead in range(1, latest + 1):
        a, u, b, age, prev = arrays[lead]
        limit = 900 if r["deadline"] == "2345" else 1799
        max_delay = int(r["minutes"]) * 60
        us = np.where((age <= limit) & np.isfinite(u) & (r["backup"] == "RSGA"), u, 10)
        alternatives = []
        for shift in (0, max_delay):
            available = (b + shift <= limit) & np.isfinite(a)
            fallback = np.where(available, a, us)
            proposed = np.where(available | ~np.isfinite(prev), fallback, prev)
            alternatives.append(((proposed - y) ** 2 - (fallback - y) ** 2).astype(int))
        flips = np.isfinite(a) & (b <= limit) & (b + max_delay > limit)
        n_ambiguous += flips.sum()
        for i, day in enumerate(dates):
            issue = day - lead * DAY
            joint[issue][0] += int(alternatives[0][i])
            joint[issue][1] += int(alternatives[1][i])
            if flips[i]:
                flexible[issue] += 1
        edges.extend(zip(*alternatives))
    floor = sum(min(q) for q in joint.values())
    upper = sum(max(q) for q in joint.values())
    base = sum(q[0] for q in joint.values())
    n = len(edges)
    active = [v for v in joint.values() if v[0] != v[1]]
    fixed = sum(a for a, b in joint.values() if a == b)
    fields(
        r,
        n=n,
        uncertain_edges=n_ambiguous,
        uncertain_files=len(flexible),
        active_files=len(active),
        base_sum=base,
        minimum_sum=floor,
        maximum_sum=upper,
        base=base / n,
        lower=floor / n,
        upper=upper / n,
        relaxed_lower=sum(map(min, edges)) / n,
        relaxed_upper=sum(map(max, edges)) / n,
    )
    if len(active) <= 16:
        all_differences = [fixed + sum(vals) for vals in itertools.product(*active)]
        need(
            (min(all_differences), max(all_differences)) == (floor, upper),
            "Whole-calendar enumeration",
        )
        return len(all_differences)
    return 0


def check_scores(folder, panels, local, obs):
    panels = {k: np.array([d[t] for t in sorted(d)]).T for k, d in panels.items()}
    tables = {}
    totals = Counter()
    enumerations = 0
    designs = {}
    for period, (a, b) in SPAN.items():
        dates = [a + i * DAY for i in range((b - a).days)]
        truth = np.array([obs[t][0] for t in dates])
        storm = np.array([obs[t][1] for t in dates])
        arrays = {}
        for j in (1, 2, 3):
            rows = [local[t, j] for t in dates]

            def seconds(z, k):
                if not z[k]:
                    return np.inf
                return (time(z[k]) - when(date.fromisoformat(z["nominal"]), "2330")).total_seconds()

            # Materialize independent second-resolution clocks and check that an
            # additional 15 minutes can never change an older copy's readiness.
            avail = np.array([seconds(z, "au_stamp") for z in rows])
            need(all(t == np.inf or t + 900 < 86400 for t in avail), "Uncertain carry")
            au = np.array([float(z["au"]) if z["au"] else np.nan for z in rows])
            us = np.array([float(z["us"]) if z["us"] else np.nan for z in rows])
            uclock = np.array([seconds(z, "us_stamp") for z in rows])
            prev = panels[period, j, "printed", "0000"][1]
            arrays[j] = (au, us, avail, uclock, prev)
        designs[period] = dates, truth, storm, arrays, plan_for(dates)
    for name, expected in [
        ("coverage", 30),
        ("services", 750),
        ("products", 96),
        ("minutes", 558),
        ("delays", 72),
    ]:
        seen = set()
        for r in reader(folder / (name + ".csv")):
            part = r["period"]
            dates, y, storm, arrays, plan = designs[part]
            key = tuple(
                r.get(k)
                for k in (
                    "period",
                    "days",
                    "clock",
                    "deadline",
                    "minute",
                    "minutes",
                    "horizons",
                    "subset",
                    "backup",
                )
            )
            need(key not in seen, "Repeated result row")
            seen.add(key)
            if name == "delays":
                count = verify_delay(r, dates, arrays, y)
                totals["enumerated_settings"] += int(count > 0)
                enumerations += count
                continue
            j = int(r["days"])
            all_days = np.ones(len(y), bool)
            if name == "minutes":
                minute = int(r["minute"])
                threshold = min(minute * 60, 1799)
                au, us, x, z, prev = arrays[j]
                cur = np.where(x <= threshold, au, np.nan)
                fallback = np.where((z <= threshold) & (r["backup"] == "RSGA"), us, 10)
                fields(r, current=np.isfinite(cur).sum())
                verify_service(r, y, cur, prev, fallback, all_days, plan)
                continue
            cur, prev, us, us_prev, alt, _ = panels[part, j, r["clock"], r["deadline"]]
            valid = np.isfinite(arrays[j][0])
            matched = np.isfinite(us) & np.isfinite(alt)
            eligible = np.isfinite(cur) & np.isfinite(us)
            if name == "coverage":
                fields(
                    r,
                    n=len(y),
                    au_absent=(~valid).sum(),
                    au_late=(valid & ~np.isfinite(cur)).sum(),
                    au_previous=np.isfinite(prev).sum(),
                    us_unavailable=np.isnan(us).sum(),
                    alt_eligible=np.isfinite(alt).sum(),
                    paired_products=matched.sum(),
                    products_differ=(matched & (us != alt)).sum(),
                    storm=storm.sum(),
                )
                for src, p in [("au", cur), ("us", us)]:
                    for cond, m in [("own", np.isfinite(p)), ("common", eligible)]:
                        v = np.abs(y[m] - p[m])
                        fields(
                            r,
                            **{
                                src + "_" + cond + "_n": len(v),
                                src + "_" + cond + "_rmse": np.sqrt(np.dot(v, v) / len(v)),
                                src + "_" + cond + "_mae": sum(v) / len(v),
                            },
                        )
                continue
            mask = {
                "all": all_days,
                "storm": storm,
                "current_us": np.isfinite(us),
                "documented": valid,
                "january_gap": np.array([t.timetuple().tm_yday > 2 for t in dates]),
            }[r["subset"]]
            if name == "products":
                mask = mask & matched
            fallback = {
                "constant5": 5,
                "constant10": 10,
                "constant20": 20,
                "RSGA": np.nan_to_num(us, nan=10.0),
                "RSGA_carry": np.where(np.isnan(us), np.nan_to_num(us_prev, nan=10.0), us),
                "daypre": np.nan_to_num(alt, nan=10.0),
            }[r["backup"]]
            verify_service(r, y, cur, prev, fallback, mask, plan)
        tables[name] = len(seen)
        need(tables[name] == expected, "Result roster " + name)
    return dict(tables=tables, delay_calendars_enumerated=enumerations, **totals)


def historical(a, b, local, obs):
    # Optional author check against pre-existing single-deadline extracts.
    us = {r["target_day_utc"]: r for r in reader(a)}
    au = {r["target_day"]: r for r in reader(b)}
    info = Counter()
    for (t, j), r in local.items():
        if j != 1 or t.year >= 2023:
            continue
        usa = us[str(t)]
        aus = au[str(t)]
        need(usa["prediction_ap"] == r["us"], "US previous value")
        need(obs[t][0] == int(aus["gfz_ap"]), "Previous observation")
        info["matched_us_and_labels"] += 1
        for k, d in [("midnight", "0000"), ("2345", "2345")]:
            stamp0 = time(r["au_stamp"])
            prior = aus["ap_" + k] if aus["state_" + k] == "available" else ""
            t0 = when_utc(t - DAY, d)
            now = r["au"] if stamp0 and (stamp0 < t0 or (d == "2345" and stamp0 == t0)) else ""
            info[k + "_prior"] += bool(prior)
            info[k + "_current"] += bool(now)
            info[k + "_gained"] += int(bool(now and not prior))
            info[k + "_lost"] += int(bool(prior and not now))
            info[k + "_different_value"] += int(bool(now and prior and now != prior))
    return dict(info)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("older", "later", "local", "tables"):
        p.add_argument(k, type=Path)
    p.add_argument("--previous", nargs=2, type=Path)
    a = p.parse_args()
    issues, panels = revisit(a.local)
    raw = verify_raw(a.older, a.later, issues)
    observation = labels(a.older)
    checked = check_scores(a.tables, panels, issues, observation)
    verified = historical(*a.previous, issues, observation) if a.previous else None
    print(
        json.dumps(
            dict(
                status="passed",
                **raw,
                issues=len(issues),
                decisions=sum(map(len, panels.values())),
                **checked,
                previous=verified,
            )
        )
    )
