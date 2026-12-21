"""Test whether the constraint learned on daypre survives another archive of the product."""

from argparse import ArgumentParser
from collections import Counter
from itertools import groupby
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from calendar_x import (
    ROOT,
    PRODUCTS,
    FORECASTS,
    FIRST,
    END,
    DAY,
    csv_rows,
    parse,
    period,
    verify,
    write,
    need,
)

sys.path.insert(0, str(ROOT.parent / "seven"))
from coherence import analyze, AP
from inverse import decisions
from timeline import outcomes

DAILY = "../dispatch/data/noaa.csv"


def copy_checks():
    verify(FORECASTS)
    verify({DAILY: "200dde04a3b2ac278b706c5133ab671309f2c8dd03cfa888db5567456091d061"})
    archive = {}
    for r in csv_rows(DAILY):
        if r["state"] != "ok":
            continue
        src = "RSGA" if r["source"] == "early" else r["source"]
        for lag in (1, 2, 3):
            k = (src, r["nominal"], lag)
            forecast = int(r[f"day{lag}"])
            need(k not in archive or archive[k] == forecast, "Boundary inconsistency")
            archive[k] = forecast
    first = {}
    for r in csv_rows("editions.csv"):
        if r["state_ap"] != "first":
            continue
        name = r["product"]
        slot = parse(r["nominal_utc"]).replace(hour=0)
        for lag in (1, 2, 3):
            d = slot + lag * DAY
            if FIRST <= d < END:
                key = (name, str(slot.date()), lag)
                need(key not in first, "Daily duplicate")
                first[key] = (int(r[f"ap{lag}"]), max(r["wmo_utc"], r["issued_utc"]))
    periods = Counter()
    for j in range((END - FIRST).days):
        d = FIRST + j * DAY
        for lag in (1, 2, 3):
            issue = str((d - lag * DAY).date())
            for pil in PRODUCTS:
                for other in ("RSGA", "daypre"):
                    new = first.get((pil, issue, lag))
                    old = archive.get((other, issue, lag))
                    status = "neither"
                    if new is not None:
                        status = (
                            "IEM" if old is None else ("agree" if old == new[0] else "different")
                        )
                    elif old is not None:
                        status = "archive"
                    periods[period(d), lag, pil, other, status] += 1
    counts = []
    for p, lag, pil, other in sorted(set(k[:-1] for k in periods)):
        stats = {
            status: periods[p, lag, pil, other, status]
            for status in ("neither", "IEM", "archive", "agree", "different")
        }
        counts.append(
            dict(period=p, lag=lag, product=pil, other=other, schedule=sum(stats.values()), **stats)
        )
    return first, counts


def routing():
    first, counts = copy_checks()
    keys = []
    for q in decisions():
        issue = q["issue"]
        if "daypre" in q["refs"]:
            prior = q["refs"]["daypre"][0]
        else:
            prior = None
        for pil in PRODUCTS:
            record = first.get((pil, issue, q["lag"]))
            if record is None:
                continue
            ap, available = record
            keys.append(
                (
                    q,
                    dict(
                        product=pil,
                        period=q["period"],
                        issue=issue,
                        target=q["target"],
                        lag=q["lag"],
                        field="new" if prior is None else "seen",
                        present=int(q["found"]),
                        proxy_ready=int(available <= issue + "T22:30:00Z"),
                        path_ready=int(q["timely"]),
                        daypre=prior,
                        daily=ap,
                        base_slot=q["base_slot"],
                    ),
                )
            )
    return counts, keys


def paths(keys):
    sky, _ = outcomes()
    items = dict.fromkeys((q["day"], r["daily"]) for q, r in keys)
    ranges = analyze([(a, sky[i]) for i, a in items])
    ranges = dict(zip(items, ranges, strict=True))
    out = []
    for q, r in keys:
        y = sky[q["day"]]
        base = int(abs(y - q["base"]).sum())
        bound = ranges[q["day"], r["daily"]]
        lo, hi = bound["lo"], bound["hi"]
        sign = int(lo > base) - int(hi < base)
        a = dict(**r, base=base, ordered=sign, margin=max(0, base - hi, lo - base), **bound)
        if q["found"]:
            path = q["evening"]
            loss = int(abs(y - path).sum())
            true_ap = int((AP[path].sum() + 4) // 8)
            actual = int(loss > base) - int(loss < base)
            a.update(
                implied=true_ap,
                coherent=int(true_ap == r["daily"]),
                observed=loss,
                contained=int(lo <= loss <= hi),
                false=int(sign != 0 and sign != actual),
            )
            need(not a["coherent"] or (not a["false"] and a["contained"]), "Path ruling")
        out.append(a)
    return out


def summary(rows):
    key = lambda r: tuple(r[k] for k in ("product", "period", "lag", "field", "present"))
    for (pil, p, lag, field, found), seq in groupby(sorted(rows, key=key), key=key):
        g = list(seq)
        info = dict(
            product=pil,
            period=p,
            lag=lag,
            field=field,
            present=found,
            n=len(g),
            by_2230=sum(v["proxy_ready"] for v in g),
            better=sum(v["ordered"] < 0 for v in g),
            worse=sum(v["ordered"] > 0 for v in g),
            large=sum(v["margin"] > 8 for v in g),
            box=sum(v["box_lo"] > v["base"] or v["box_hi"] < v["base"] for v in g),
        )
        if field == "seen":
            info["same_ap"] = sum(v["daypre"] == v["daily"] for v in g)
        if found:
            info.update({k: sum(v[k] for v in g) for k in ("coherent", "contained", "false")})
        yield info


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    counts, keys = routing()
    write(a.out / "agreement.csv", counts)
    rows = paths(keys)
    write(a.out / "wire_paths.csv", rows)
    write(a.out / "wire_bounds.csv", list(summary(rows)))
    print(len(keys), "daily fields", len(counts), "archive comparisons")
