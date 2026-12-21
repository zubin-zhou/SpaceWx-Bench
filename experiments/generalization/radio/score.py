"""Score the fixed D6 experiments, including dated inputs and matched updates."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from panel import (
    np,
    CHANGES,
    DIRECT,
    BASE,
    CHECKS,
    LEARNED,
    COLUMNS,
    FAMILIES,
    ALL,
    HORIZONS,
    MASK,
    CALENDARS,
    scope,
    count,
    build,
    verifications,
    available,
    fmt,
    require,
    sha,
    FREEZE,
    SCORING,
)
from grid import export, save, read
from intervals import Contrasts


def errors(y, values, mask):
    okay = mask & available(y) & available(values)
    err = values[okay] - y[okay]
    return dict(
        n=len(err),
        mae=fmt(np.abs(err).mean()) if len(err) else "",
        rmse=fmt(np.sqrt(np.mean(err**2))) if len(err) else "",
        bias=fmt(err.mean()) if len(err) else "",
    )


def compare_verification(tables, era, span, ys):
    mask = span & (ys["full_followup"] == 1)
    d = ys["dsd"]
    k = ys["early"]
    m = ys["last"]
    paired = mask & available(d) & available(k) & available(m)
    tables["verification"].append(
        dict(
            era=era,
            scheduled=count(span),
            observed=count(span & available(d)),
            followup=count(mask),
            early=count(mask & available(k)),
            last=count(mask & available(m)),
            complete=count(paired),
            different_early=count(paired & (d != k)),
            different_last=count(paired & (d != m)),
            revisions=count(paired & (k != m)),
        )
    )
    return paired


def overlaps():
    rows = defaultdict(dict)
    for t in read(HERE / "data/daily.csv"):
        rows[t["date"]][t["primary"]] = t
    out = []
    for date, x in sorted(rows.items()):
        if "0" not in x:
            continue
        a, b = x["1"], x["0"]
        out.append(
            dict(
                date=date,
                primary=a["source"],
                secondary=b["source"],
                value=a["flux"],
                other=b["flux"],
                defined=int(bool(a["flux"] and b["flux"])),
                same=int(a["flux"] == b["flux"]) if a["flux"] and b["flux"] else "",
            )
        )
    require(len(out) == 457, "Overlapping DSD files")
    return out


def window(tables, frame, era, span, ys, paired):
    h = frame.lead
    y = ys["dsd"]
    measured = span & available(y)
    r = frame.raw
    p = frame.values
    models = LEARNED if h in HORIZONS and np.any(span & scope(LEARNED[0])) else ()
    methods = (*BASE, "report", "long", *CHECKS, *models)
    for tag in methods:
        active = span & scope(tag)
        if not np.any(active):
            continue
        direct = r[tag] if tag in r else p[tag]
        sent = active & available(direct)
        require(np.all(available(p[tag])[active]), "Missing full-calendar value")
        details = dict(
            era=era,
            lead=h,
            method=tag,
            scheduled=count(active),
            observed=count(active & available(y)),
            direct=count(sent),
            fallback=count(active & ~sent),
        )
        for code, fore in (("full", p[tag]), ("direct", direct)):
            tables["scores"].append(dict(**details, view=code, **errors(y, fore, active)))
        for truth in ("dsd", "early", "last"):
            tables["labels"].append(
                dict(**details, truth=truth, **errors(ys[truth], p[tag], active & paired))
            )
    for i in (1, 2, 3):
        usable = frame.nominal[i]
        chosen = frame.originday == i
        require(not np.any(chosen & ~usable), "Ineligible origin")
        tables["slots"].append(
            dict(
                era=era,
                lead=h,
                position=i,
                scheduled=count(span),
                eligible=count(usable & span),
                selected=count(chosen & span),
                measured=count(chosen & measured),
                **errors(y, r["daily"], span & chosen),
            )
        )
    for tag in ("daily", "weekly", "report", "long", "evening", "combined"):
        mask = span & scope(tag)
        if not np.any(mask):
            continue
        selected = available(r[tag]) & mask
        active = np.flatnonzero(selected)
        minutes = (
            [int(frame.rows[i][tag + "_lead_minutes"]) for i in active]
            if tag in ("daily", "weekly", "report", "long")
            else []
        )
        tables["release"].append(
            dict(
                era=era,
                lead=h,
                method=tag,
                scheduled=count(mask),
                available=count(selected),
                distinct_docs=len(set(frame.doc[tag][selected])),
                distinct_origins=len(set(frame.origin[tag][selected])),
                distinct_issues=len(set(frame.printed[tag][selected])),
                min_minutes=min(minutes) if minutes else "",
                median_minutes=fmt(np.median(minutes)) if minutes else "",
                max_minutes=max(minutes) if minutes else "",
            )
        )
    return models


def direct_pairs(tables, c, frame):
    era = c.label
    span = c.active
    y = c.y
    h = frame.lead
    for a, b in combinations(DIRECT[:4], 2):
        region = scope(a) & scope(b)
        if not np.any(span & region):
            continue
        pair = region & available(frame.raw[a]) & available(frame.raw[b])
        x, z = frame.raw[a], frame.raw[b]
        agree = x == z
        lhs = errors(y, x, pair & span)
        rhs = errors(y, z, pair & span)
        tables["pairing"].append(
            dict(
                era=era,
                lead=h,
                first=a,
                second=b,
                scheduled=count(region & span),
                sent_first=count(region & span & available(x)),
                sent_second=count(region & span & available(z)),
                both=count(pair & span),
                agree=count(pair & span & agree),
                differ=count(pair & span & ~agree),
                paired=lhs["n"],
                mae_first=lhs["mae"],
                mae_second=rhs["mae"],
                rmse_first=lhs["rmse"],
                rmse_second=rhs["rmse"],
            )
        )
        for name, sub in (("issued", pair), ("different", pair & ~agree)):
            c.add("products", h, name, a, b, x, z, sub)
        c.add("fallback", h, "common", a, b, frame.values[a], frame.values[b], region)


def fixed(tables, c, frame):
    p = frame.values
    h = frame.lead
    x = p["persistence"]
    for rule in ("rotation", "weekly", "daily", "combined", "blend", "report", "long"):
        region = scope(rule)
        if not np.any(c.active & region):
            continue
        c.add("rule", h, "all", rule, "persistence", p[rule], x, region)
        issued = region & available(frame.raw[rule])
        c.add("rule", h, "issued", rule, "persistence", p[rule], x, issued)
        if rule not in ("combined",):
            c.add("rule", h, "all", "combined", rule, p["combined"], p[rule], region)
    changes = {
        "first": "persistence",
        "first_daily": "daily",
        "first_weekly": "weekly",
        "first_combined": "combined",
        "first_blend": "blend",
        "digits_daily": "daily",
        "digits_weekly": "weekly",
        "digits": "combined",
        "tails_daily": "daily",
        "tails_weekly": "weekly",
        "tails": "combined",
        "evening": "daily",
        "evening_combined": "combined",
        "nominal": "long",
    }
    for alt, ref in changes.items():
        region = scope(alt)
        if not np.any(c.active & region):
            continue
        a, b = p[alt], p[ref]
        altered = region & (a != b)
        count_here = lambda v: count(c.active & region & v)
        tables["screen"].append(
            dict(
                era=c.label,
                lead=h,
                check=alt,
                reference=ref,
                scheduled=count_here(MASK),
                introduced=count_here(available(frame.raw[alt]) & ~available(frame.raw[ref])),
                lost=count_here(~available(frame.raw[alt]) & available(frame.raw[ref])),
                change=count_here(altered),
            )
        )
        c.add("screen", h, "all", alt, ref, a, b, region)
        c.add("screen", h, "different", alt, ref, a, b, altered)


def learning(c, frame, models):
    if not models:
        return
    p = frame.values
    h = frame.lead
    for m in models:
        for rule in ("combined", "persistence", "weekly", "daily", "blend", "rotation"):
            c.add("model_rule", h, "all", m, rule, p[m], p[rule], scope(m))
    for x in COLUMNS:
        a, b = "tree_" + x, "ridge_" + x
        c.add("model", h, "all", a, b, p[a], p[b], scope(a))
    for kind in FAMILIES:
        for add, base in (
            ("both", "weekly"),
            ("both", "daily"),
            ("both", "obs"),
            ("daily", "obs"),
            ("weekly", "obs"),
            ("daily", "weekly"),
        ):
            a = kind + "_" + add
            b = kind + "_" + base
            sub = scope(a)
            c.add("inputs", h, "all", a, b, p[a], p[b], sub)
            if add == "both" and base == "weekly":
                for tag, mask in (
                    ("issued", available(frame.raw["daily"])),
                    ("absent", ~available(frame.raw["daily"])),
                    ("different", p[a] != p[b]),
                ):
                    c.add("inputs", h, tag, a, b, p[a], p[b], mask & sub)


def shifts(tables, c, early, late):
    h = late.lead
    prior = early.lead
    x = late.values["persistence"]
    models = LEARNED if prior % 24 == h % 24 == 0 and np.any(c.active & scope(LEARNED[0])) else ()
    for method in (*BASE, "report", "long", "evening", "evening_combined", *models):
        region = scope(method)
        here = c.active & region
        if not np.any(here):
            continue
        a = late.values[method]
        b = early.values[method]
        for sample, condition in (
            ("all", region),
            ("different", region & (a != b)),
            ("unchanged", region & (a == b)),
        ):
            c.add("update", h, sample, method, method, a, b, condition, prior)
            if method in (
                "combined",
                "daily",
                "weekly",
                "evening_combined",
                "blend",
                "long",
                "report",
            ):
                c.add("at_later", h, sample, method, "persistence", a, x, condition, prior)
        if method in models:
            continue
        raw0 = available(early.raw[method])
        raw1 = available(late.raw[method])
        joint = raw0 & raw1
        n = lambda test: count(here & test)
        changed_source = (
            late.source != early.source if method in ("combined", "blend") else raw0 != raw1
        )
        if method == "evening_combined":
            changed_source = late.evening_source != early.evening_source
        key = "combined" if method == "blend" else method
        if key in early.doc:
            replaced = n(joint & (late.doc[key] != early.doc[key]))
            new_origin = n(joint & ((late.origin[key] != early.origin[key]) | changed_source))
            issued = n(joint & ((late.printed[key] != early.printed[key]) | changed_source))
        else:
            replaced = new_origin = issued = ""
        tables["changes"].append(
            dict(
                era=c.label,
                prior=prior,
                lead=h,
                method=method,
                scheduled=count(here),
                earlier=n(raw0),
                later=n(raw1),
                introduced=n(~raw0 & raw1),
                lost=n(raw0 & ~raw1),
                source_change=n(changed_source),
                both=n(joint),
                document_change_both=replaced,
                issue_change_both=issued,
                origin_change_both=new_origin,
                value_change_both=n(joint & (late.raw[method] != early.raw[method])),
                change=n(a != b),
            )
        )
    a, b = late.values["combined"], early.values["combined"]
    for change in ("source", "origin", "copy", "retained", "fallback"):
        switch = late.source != early.source
        route = ~switch & (late.origin["combined"] != early.origin["combined"])
        version = ~switch & ~route & (late.doc["combined"] != early.doc["combined"])
        still = ~switch & ~route & ~version
        test = {
            "source": switch,
            "origin": route,
            "copy": version,
            "retained": still,
            "fallback": late.source == "obs",
        }[change]
        c.add("service", h, change, "combined", "combined", a, b, test, prior)
    for src0 in ("daily", "weekly", "obs"):
        for src1 in ("daily", "weekly", "obs"):
            idx = c.active & (early.source == src0) & (late.source == src1)
            ok = idx & available(c.y)
            tables["paths"].append(
                dict(
                    era=c.label,
                    prior=prior,
                    lead=h,
                    start=src0,
                    end=src1,
                    scheduled=count(idx),
                    paired=count(ok),
                    changed=count(idx & (a != b)),
                    loss_sum=fmt((np.abs(a[ok] - c.y[ok]) - np.abs(b[ok] - c.y[ok])).sum()),
                )
            )


def decomposition(tables, c, early, late, method):
    f0 = early.raw[method]
    f1 = late.raw[method]
    x0 = early.raw["persistence"]
    x1 = late.raw["persistence"]
    prior = early.lead
    h = late.lead
    origin = early.origin[method] != late.origin[method]
    ok = available(f0) & available(f1) & available(x0) & available(x1) & origin
    require(np.all(early.step[ok] > 0) and np.all(late.step[ok] > 0), "No observation exposure")
    fixed = x1 + (f0 - x0)
    reverse = x0 + (f1 - x1)
    ratio = np.divide(late.step, early.step, out=np.zeros(len(f0)), where=early.step > 0)
    scaled = x1 + ratio * (f0 - x0)
    values = {
        "old": f0,
        "new": f1,
        "old_obs": x0,
        "new_obs": x1,
        "level": fixed,
        "increment": reverse,
        "scaled": scaled,
    }
    loss = {k: np.abs(v - c.y) for k, v in values.items()}
    part1 = (loss["level"] - loss["old"] + loss["new"] - loss["increment"]) / 2
    part2 = (loss["increment"] - loss["old"] + loss["new"] - loss["level"]) / 2
    delta = loss["new"] - loss["old"]
    require(np.allclose((part1 + part2)[ok], delta[ok], equal_nan=True), "Allocation")
    groups = (
        ("all", ok),
        ("new_date", ok & (late.step != early.step)),
        ("different", ok & (f1 != f0)),
        ("unchanged", ok & (f1 == f0)),
    )
    for sample, sub in groups:
        valid = c.active & sub
        paired = valid & available(c.y)
        n = count(paired)
        avg = lambda v: fmt(np.mean(v[paired])) if n else ""
        tables["allocation"].append(
            dict(
                era=c.label,
                prior=prior,
                lead=h,
                method=method,
                sample=sample,
                eligible=count(valid),
                paired=n,
                change=count(paired & (f1 != f0)),
                new_date=count(paired & (late.step != early.step)),
                **{"mae_" + tag: avg(val) for tag, val in loss.items()},
                mae_change=avg(delta),
                by_level=avg(part1),
                by_increment=avg(part2),
            )
        )
        for name in ("old", "old_obs", "new_obs", "level", "increment", "scaled"):
            c.add(method + "_matched", h, sample, "new", name, f1, values[name], sub, prior)
        for name, value in (("by_level", part1), ("by_increment", part2)):
            c.record(method + "_matched", h, prior, sample, name, "allocation", sub, value)


def evidence(frames):
    out = []
    for h, frame in frames.items():
        for t, r in enumerate(frame.rows):
            key = frame.doc["daily"][t]
            wk = frame.doc["weekly"][t]

            cells = dict(
                target_utc=r["target_utc"],
                lead=h,
                decision_utc=r["decision_utc"],
                chosen=frame.source[t],
                day_count=frame.originday[t] if key else "",
                daily=key,
                weekly=wk,
            )
            for name in ("daily", "weekly"):
                cells[name + "_issued"] = frame.printed[name][t]
                cells[name + "_available"] = frame.ready[name][t]
            cells.update(
                obs_date=r["obs_date"], obs=r["persistence"], pred=fmt(frame.values["combined"][t])
            )
            out.append(cells)
    return out


def score(grid, fit, out):
    out.mkdir(parents=True, exist_ok=False)
    data = defaultdict(list)
    frames = build(grid, fit)
    data["observations"], ys = verifications()
    y = ys["dsd"]
    data["overlaps"] = overlaps()
    data["origins"] = evidence(frames)
    for era, span in CALENDARS.items():
        paired = compare_verification(data, era, span, ys)
        comparisons = Contrasts(era, y)
        for h in ALL:
            frame = frames[h]
            models = window(data, frame, era, span, ys, paired)
            direct_pairs(data, comparisons, frame)
            fixed(data, comparisons, frame)
            learning(comparisons, frame, models)
        for prior, later in CHANGES:
            shifts(data, comparisons, frames[prior], frames[later])
            if (prior, later) in ((48, 24), (24, 21)):
                for name in ("daily", "evening"):
                    decomposition(data, comparisons, frames[prior], frames[later], name)
        data["contrasts"].extend(comparisons.finish())
    files = {}
    for title, rows in data.items():
        path = out / (title + ".csv")
        export(path, rows)
        files[title] = dict(rows=len(rows), sha256=sha(path))
    counts = Counter(x["study"] for x in data["contrasts"])
    evidence_info = dict(run=FREEZE, rules=SCORING, tables=files, comparisons=dict(counts))
    save(out / "scores.json", evidence_info)
    print(
        "Tables",
        len(files),
        "rows",
        sum(len(values) for values in data.values()),
        "contrasts",
        len(data["contrasts"]),
        sha(out / "scores.json"),
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for k in ("grid", "fit", "out"):
        p.add_argument("--" + k, type=Path, required=True)
    args = p.parse_args()
    score(args.grid, args.fit, args.out)
