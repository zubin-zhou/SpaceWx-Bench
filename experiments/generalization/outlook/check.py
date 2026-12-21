"""Independent calendar, cost, geometry and resampling checks. No scoring imports."""

import argparse
from collections import defaultdict, Counter, namedtuple
import csv
from datetime import datetime, timedelta
from fractions import Fraction as Q
from hashlib import sha256
import itertools
import json
import math
from pathlib import Path

import numpy as np

DIR = Path(__file__).resolve().parent
SLOTS = (72, 48, 24)
Moment = namedtuple("Moment", "id family nominal printed stamp k")
BASE = Moment("", "backup", None, None, None, 9)
NUMBERS = dict(
    decisions=4107, timing=27, daily=324, deltas=306, patterns=72, early=9, actions=99, losses=1053
)
NAMES = (
    "always",
    "never",
    "only72",
    "only48",
    "only24",
    "first72",
    "first48",
    "short",
    "repeat",
    "distinct",
    "edition",
)
DAYS = [datetime(2023, 1, 1) + timedelta(days=k) for k in range(1369)]


def need(ok, note):
    if not ok:
        raise ValueError(note)


def rows(file):
    with file.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def dt(s):
    return datetime.fromisoformat(s.rstrip("Z"))


def read_data():
    weekly = defaultdict(list)
    short = defaultdict(list)
    versions = defaultdict(set)
    for r in rows(DIR / "weekly.csv"):
        item = Moment(
            r["file"],
            "weekly",
            dt(r["week"]),
            dt(r["issued_utc"]),
            dt(r["wmo_utc"]),
            3 * int(r["largest_kp"]),
        )
        weekly[dt(r["target_date"])].append(item)
        versions[item.printed].add(item.nominal)
    need(all(len(w) == 1 for w in versions.values()), "Table week ambiguity")
    for r in rows(DIR.parent / "seven/evening.csv"):
        if r["state"] == "ok":
            q = max(int(v) for k, v in r.items() if k.startswith("kp_"))
            short[dt(r["target_date"])].append(
                Moment(
                    r["file"],
                    "evening",
                    dt(r["nominal_utc"]),
                    dt(r["issued_utc"]),
                    dt(r["modified_utc"]),
                    q,
                )
            )
    groups = defaultdict(list)
    verify = defaultdict(list)
    for src in ["data", "data-2026"]:
        for r in rows(DIR.parent / "kp" / src / "updates.csv"):
            if r["kp_thirds"]:
                groups[
                    (
                        r["file"],
                        dt(r["target_utc"][:10]),
                        dt(r["scheduled_utc"]),
                        dt(r["issued_utc"]),
                        dt(r["modified_utc"]),
                    )
                ].append(int(r["kp_thirds"]))
        for r in rows(DIR.parent / "kp" / src / "observations.csv"):
            verify["GFZ", dt(r["target_utc"][:10])].append(int(r["kp_thirds"]))
    for (file, d, nominal, header, stamp), track in groups.items():
        need(len(track) == 8, "Incomplete path")
        short[d].append(Moment(file, "twice", nominal, header, stamp, max(track)))
    for r in rows(DIR.parent / "kp/estimated.csv"):
        verify["DGD", dt(r["target_utc"][:10])].append(int(r["estimated_thirds"]))
    need(all(len(a) == 8 for a in verify.values()), "Verification bins")
    return weekly, short, {k: max(u) for k, u in verify.items()}


class Audit:
    def __init__(self, folder):
        self.folder = folder
        self.verifications = 0
        self.intervals = 0
        self.data = {}
        for tab, n in NUMBERS.items():
            items = rows(folder / (tab + ".csv"))
            need(len(items) == n, tab)
            self.data[tab] = items

    def match(self, tab, keys):
        d = self.data[tab]
        k = tuple(keys)
        if not isinstance(d, dict):
            self.data[tab] = {tuple(s[tag] for tag in k): s for s in d}
            need(len(d) == len(self.data[tab]), "Unexpected duplicate in " + tab)
        token = tuple(str(x) for x in keys.values())
        row = self.data[tab].pop(token)

        def validate(**values):
            need(set(row) == set(k) | set(values), (tab, set(row) ^ set(values) ^ set(k)))
            for key, v in values.items():
                self.verifications += 1
                if isinstance(v, (float, np.floating)):
                    ok = math.isclose(float(row[key]), v, rel_tol=6e-11, abs_tol=1e-13)
                elif isinstance(v, set):
                    ok = set(row[key].split()) == v and len(v) == len(row[key].split())
                else:
                    ok = str(v) == row[key]
                need(ok, (tab, token, key, v, row[key]))

        return validate


def dec(audit, d, w, s, t):
    goal = d - timedelta(hours=t)
    week = [x for x in w if x.nominal <= goal and x.printed <= goal]
    proxy = max(week, key=lambda x: (x.nominal, x.printed, -int(x.id[7:19])), default=BASE)
    days = [x for x in s if max(x.nominal, x.printed) <= goal]
    candidate = max(days, key=lambda x: x.nominal, default=BASE)
    pool = [x for x in week if x.stamp <= goal]
    eligible = [x for x in days if x.stamp <= goal]
    last = max(pool, key=lambda x: (x.nominal, x.stamp), default=BASE)
    first = min((q for q in pool if q.nominal == last.nominal), key=lambda x: x.stamp, default=BASE)
    path = max(eligible, key=lambda x: x.nominal, default=BASE)
    dif = dict(
        short_channel=path.family if path.id else "",
        weekly_print_changes=int(proxy != last),
        weekly_print_too_soon=int(proxy != BASE and proxy not in pool),
        short_print_changes=int(candidate != path),
        short_print_too_soon=int(candidate != BASE and candidate not in eligible),
    )
    triple = {"latest": last, "first": first, "short": path}
    for k, val in triple.items():
        dif.update(
            {
                k + "_file": val.id,
                k + "_thirds": val.k if val.id else "",
                k + "_age_s": int((goal - val.printed).total_seconds()) if val.id else "",
            }
        )
    audit.match("decisions", dict(target=str(d.date()), lead_h=t))(
        deadline=goal.isoformat() + "Z", **dif
    )
    return triple, dif


def time_checks(audit, p, day_panel, records):
    for t, u in itertools.product(SLOTS, ("latest", "first", "short")):
        data = [records[d, t][1] for d in day_panel]
        ages = [r[u + "_age_s"] for r in data if r[u + "_file"]]
        tip = "short" if u == "short" else "weekly"
        audit.match("timing", dict(period=p, lead_h=t, source=u))(
            days=len(data),
            direct=len(ages),
            oldest_s=max(ages, default=""),
            youngest_s=min(ages, default=""),
            age_s_sum=sum(ages),
            changed_at_print=sum(r[tip + "_print_changes"] for r in data) if u != "first" else "",
            too_soon_at_print=sum(r[tip + "_print_too_soon"] for r in data) if u != "first" else "",
            copy_diff=sum(r["latest_file"] != r["first_file"] for r in data)
            if u == "first"
            else "",
            value_diff=sum(r["latest_thirds"] != r["first_thirds"] for r in data)
            if u == "first"
            else "",
        )


def grid(records, days, policy):
    z = {}
    for d in days:
        retained = records[d, 72][0][policy]
        for h in SLOTS:
            info, _ = records[d, h]
            weekly, short = info[policy], info["short"]
            active = weekly if short == BASE else short
            z[d, h] = dict(
                weekly=weekly,
                short=short,
                combined=active,
                carry=retained if short == BASE else short,
                constant=BASE._replace(family="constant"),
                rounded=active._replace(k=3 * round(active.k / 3)),
            )
    return z


def selector(order, y):
    if len(order) == 0:
        return 0
    ids = []
    editions = []
    for j, (lead, obs) in enumerate(order):
        if y == "repeat" and j == 1:
            return lead
        ids.append((obs.family, obs.id))
        editions.append((obs.family, obs.printed if obs.family == "weekly" else obs.id))
        if (y == "distinct" and len(set(ids)) == 2) or (y == "edition" and len(set(editions)) == 2):
            return lead
    return 0


def acting(d, line):
    positives = [(h, line[d, h]["combined"]) for h in SLOTS if line[d, h]["combined"].k >= 15]
    ids = {t for t, x in positives}
    r = dict(
        always=72,
        never=0,
        first72=max(ids, default=0),
        first48=max(ids - {72}, default=0),
        short=max((h for h in SLOTS if line[d, h]["short"].k >= 15), default=0),
    )
    r.update({"only" + str(h): h if h in ids else 0 for h in SLOTS})
    r.update({k: selector(positives, k) for k in ("repeat", "distinct", "edition")})
    return r


def geometry(planes, k):
    """All feasible intersections of pairs of boundary lines, independent of clipping."""
    a, b, c = planes[k]
    bounds = [(1, 0, -1), (0, 1, -1), (-1, 0, 0), (0, -1, 0)]
    bounds.extend((a - u, b - v, c - w) for u, v, w in planes.values())
    pts = set()
    for (p, q, r), (i, j, rhs) in itertools.combinations(bounds, 2):
        det = p * j - q * i
        if not det:
            continue
        x = Q(q * rhs - r * j, det)
        y = Q(r * i - p * rhs, det)
        if all(t * x + v * y + g <= 0 for t, v, g in bounds):
            pts.add((x, y))
    area = Q()
    if len(pts) > 2:
        x0 = sum(p for p, _ in pts) / len(pts)
        y0 = sum(q for _, q in pts) / len(pts)
        z = sorted(pts, key=lambda xy: math.atan2(xy[1] - y0, xy[0] - x0))
        area = (
            sum(
                abs((r - x0) * (s - y0) - (t - x0) * (u - y0))
                for (r, u), (t, s) in zip(z, z[1:] + z[:1], strict=True)
            )
            / 2
        )
    return dict(
        shape=("empty", "point", "line")[len(pts)] if len(pts) <= 2 else "polygon",
        vertices={f"{x}:{y}" for x, y in pts},
        area_exact=str(area),
        equivalent={t for t, y in planes.items() if y == planes[k]},
    )


class Blocks:
    def __init__(self, dates):
        self.groups = [(d.year, (d - datetime(d.year, 1, 1)).days // 28) for d in dates]
        self.levels = sorted(set(self.groups))
        k = len(self.levels)
        self.table = np.random.default_rng(141272).multinomial(k, [1 / k] * k, 10000)

    def interval(self, audit, raw, unit):
        kept = [(key, int(n)) for key, n in zip(self.groups, raw, strict=True) if n is not None]
        dx = Counter()
        for key, v in kept:
            dx[key] += v
        count = Counter(key for key, _ in kept)
        a = [dx[k] for k in self.levels]
        n = [count[k] for k in self.levels]
        used = sum(1 for u in a if u)
        mult = np.einsum("ij,j->i", self.table, np.array(n))
        val = np.einsum("ij,j->i", self.table, np.array(a))
        sims = mult > 0
        lo = hi = ""
        if used >= 2 and sims.sum() >= 9500:
            ordered = np.sort(val[sims] / (unit * mult[sims]))

            def perc(q):
                j, r = divmod((len(ordered) - 1) * q, 40)
                return (ordered[j] * (40 - r) + ordered[min(j + 1, len(ordered) - 1)] * r) / 40

            lo, hi = perc(1), perc(39)
            audit.intervals += 1
        extra = {}
        for typ, fun in [("block", lambda x: x), ("year", lambda x: x[0])]:
            drops = []
            for k in {fun(i) for i in self.levels}:
                take = [v for j, v in kept if fun(j) != k]
                if take:
                    drops.append(sum(take) / (unit * len(take)))
            extra[typ + "_min"] = min(drops, default="")
            extra[typ + "_max"] = max(drops, default="")
            extra[typ + "_ties"] = drops.count(0)
            extra[typ + "_opposite"] = sum(sum(a) * z < 0 for z in drops)
        return dict(
            n=len(kept),
            raw_delta=sum(a),
            divisor=unit,
            delta=sum(a) / (unit * len(kept)) if kept else "",
            blocks=len(a),
            active_blocks=used,
            valid_draws=int(sims.sum()),
            low=lo,
            high=hi,
            **extra,
        )


def performance(audit, days, keys, pred, y, draws):
    for h in SLOTS:
        for k in ("weekly", "short", "combined", "carry", "rounded", "constant"):
            for support in ("service", "direct"):
                sel = [d for d in days if support == "service" or pred[d, h][k].family != "backup"]

                def point(d):
                    return pred[d, h][k]

                error = sum(abs(point(d).k - y[d]) for d in sel)
                table = Counter((point(d).k >= 15, y[d] >= 15) for d in sel)
                source = Counter(point(d).family for d in sel)
                ages = [
                    int((d - point(d).printed).total_seconds()) - h * 3600
                    for d in sel
                    if point(d).id
                ]
                audit.match("daily", dict(**keys, lead_h=h, policy=k, support=support))(
                    n=len(sel),
                    direct=len(sel) - source["backup"],
                    error_thirds=error,
                    mae=error / 3 / len(sel) if sel else "",
                    hits=table[True, True],
                    misses=table[False, True],
                    false_alarms=table[True, False],
                    correct_negatives=table[False, False],
                    age_n=len(ages),
                    age_s_sum=sum(ages),
                    age_s_max=max(ages, default=""),
                    **{f: source[f] for f in ("weekly", "evening", "twice", "constant", "backup")},
                )
        for other in ["weekly", "short", "carry", "rounded", "constant"] + (
            ["previous"] if h < 72 else []
        ):
            for support in ["service", "paired"]:
                score = Counter()
                vals = []
                for d in days:
                    x = pred[d, h]["combined"]
                    z = pred[d, h + 24]["combined"] if other == "previous" else pred[d, h][other]
                    if support == "paired" and (x == BASE or z == BASE):
                        vals.append(None)
                        continue
                    vals.append(abs(x.k - y[d]) - abs(z.k - y[d]))
                    change = (x.id, x.family) != (z.id, z.family)
                    score["source_changes"] += change
                    score["source_only"] += change and x.k == z.k
                    score["values"] += x.k != z.k
                    sign = (x.k >= 15) - (z.k >= 15)
                    score["alarms"] += abs(sign)
                    score["hit_delta"] += sign * (y[d] >= 15)
                    score["false_delta"] += sign * (y[d] < 15)
                audit.match("deltas", dict(**keys, lead_h=h, reference=other, support=support))(
                    **{
                        k: score[k]
                        for k in (
                            "source_changes",
                            "source_only",
                            "values",
                            "alarms",
                            "hit_delta",
                            "false_delta",
                        )
                    },
                    **draws.interval(audit, vals, 3),
                )


def patterns(audit, days, keys, pred, y, act):
    advances = Counter()
    masks = defaultdict(list)
    for d in days:
        u, v = act[d]["first72"], act[d]["first48"]
        if u == v:
            advances["unchanged"] += 1
        else:
            need(u == 72, "Non-causal change")
            advances[f"from{v}_" + ("event" if y[d] >= 15 else "quiet")] += 1
        masks["".join("1" if pred[d, h]["combined"].k >= 15 else "0" for h in SLOTS)].append(d)
    audit.match("early", keys)(
        n=len(days),
        unchanged=advances["unchanged"],
        **{
            f"from{k}_{q}": advances[f"from{k}_{q}"]
            for k in (0, 48, 24)
            for q in ("event", "quiet")
        },
    )
    for i in range(8):
        code = f"{i:03b}"
        sel = masks[code]
        vals = {}
        for u, v in itertools.combinations(SLOTS, 2):
            vals[f"same{u}_{v}"] = sum(
                pred[d, u]["combined"].id == pred[d, v]["combined"].id != "" for d in sel
            )
        audit.match("patterns", dict(**keys, positives=code))(
            n=len(sel),
            events=sum(y[d] >= 15 for d in sel),
            changed_distinct=sum(act[d]["repeat"] != act[d]["distinct"] for d in sel),
            changed_edition=sum(act[d]["edition"] != act[d]["distinct"] for d in sel),
            **vals,
        )


def utilities(audit, days, keys, pred, y, draws):
    act = {d: acting(d, pred) for d in days}
    patterns(audit, days, keys, pred, y, act)
    planes = {}
    rows = {}
    for policy in NAMES:
        cells = Counter((act[d][policy], y[d] >= 15) for d in days)
        count = len(days) - cells[0, 0] - cells[0, 1]
        late = cells[48, 1] + 2 * cells[24, 1]
        planes[policy] = 2 * count, late, 2 * cells[0, 1]
        rows[policy] = dict(
            n=len(days),
            misses=cells[0, 1],
            actions=count,
            late_twice=late,
            correct_negatives=cells[0, 0],
            **{f"hit{h}": cells[h, 1] for h in SLOTS},
            **{f"false{h}": cells[h, 0] for h in SLOTS},
        )
    for p in NAMES:
        a, b, c = planes[p]
        audit.match("actions", dict(**keys, rule=p))(
            **rows[p],
            **geometry(planes, p),
            cost_per_day=(2 * a + 5 * b + 10 * c) / (20 * len(days)),
        )
    for fee, fraction in itertools.product((1, 4, 10), (0, 5, 10)):

        def loss(d, t):
            if t == 0:
                return 20 if y[d] >= 15 else 0
            return fee + ((72 - t) // 24) * fraction * int(y[d] >= 15)

        total = {p: [loss(d, act[d][p]) for d in days] for p in NAMES}
        for p, r in [
            *((a, "first48") for a in NAMES),
            ("distinct", "repeat"),
            ("edition", "distinct"),
        ]:
            delta = [x - z for x, z in zip(total[p], total[r], strict=True)]
            audit.match(
                "losses", dict(**keys, c=Q(fee, 20), d=Q(fraction, 10), rule=p, reference=r)
            )(cost_per_day=sum(total[p]) / (20 * len(days)), **draws.interval(audit, delta, 20))


def run(path, report):
    audit = Audit(path)
    weekly, near, truth = read_data()
    records = {(d, t): dec(audit, d, weekly[d], near[d], t) for d in DAYS for t in SLOTS}
    periods = {
        "2023-25": [d for d in DAYS if d.year < 2026],
        "2026": [d for d in DAYS if d.year == 2026],
        "2026-Jan28": [d for d in DAYS if d >= datetime(2026, 1, 28)],
    }
    sets = {
        p: {
            (x.family, x.id) for d in days for h in SLOTS for x in records[d, h][0].values() if x.id
        }
        for p, days in periods.items()
    }
    need(not sets["2023-25"] & sets["2026-Jan28"], "Overlap in disjoint test")
    for p, days in periods.items():
        draws = Blocks(days)
        time_checks(audit, p, days, records)
        for v, s in (("latest", "GFZ"), ("latest", "DGD"), ("first", "GFZ")):
            keys = dict(period=p, version=v, truth=s)
            grid0 = grid(records, days, v)
            obs = {d: truth[s, d] for d in days}
            performance(audit, days, keys, grid0, obs, draws)
            utilities(audit, days, keys, grid0, obs, draws)
    need(not any(audit.data.values()), "Unchecked rows")
    result = dict(
        status="passed",
        decisions=len(records),
        rows=sum(NUMBERS.values()),
        cells=audit.verifications,
        intervals=audit.intervals,
        regions=99,
        shared_files=len(sets["2023-25"] & sets["2026"]),
        files={f.name: sha256(f.read_bytes()).hexdigest() for f in sorted(path.glob("*.csv"))},
    )
    need(len(result["files"]) == len(NUMBERS), "Unreviewed output")
    with report.open("x", encoding="utf8", newline="") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print({k: v for k, v in result.items() if k != "files"})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("report", type=Path)
    a = p.parse_args()
    run(a.folder, a.report)
