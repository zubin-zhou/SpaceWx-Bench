"""Score the locked D6 predictions. Keep calendar, current-pair and old-pair supports distinct."""
from argparse import ArgumentParser
from datetime import datetime
from pathlib import Path

import numpy as np

from estimate import MODELS, VIEWS, issue
from locked import (
    HERE, KEY, LEADS, PLAN, YEARS, index, load, must, read, save, sha, verify, write,
)
from supply import labels, verify_menu
from uncertainty import bands, weights

SEAL = "d33b23c6fef107e3eeac0a3371f6998312e6836e4640eed5f8905cd91675f2bc"
SUPPLY = "553115d9375bccba92ac300dd27eec22405d9aa0465de7fca53fab789360b188"
ARMS = ("x", "f", "half") + MODELS
PRIMARY = [(h, "H_plus", "H") for h in LEADS]+[(h, "P_plus", "P") for h in LEADS[:2]]
CHECKS = ([(h, base+k, base) for k in ("_innovation", "_copy") for h, _, base in PRIMARY]
          + [(h, "S_plus", "S") for h in LEADS])
EXTRA = ([(h, a, b) for h in LEADS for a, b in [
    ("f", "x"), ("half", "x"), ("L_plus", "L"), ("H", "L"), ("H_plus", "half"),
    ("H_plus", "x"), ("H", "x"), ("H_plus", "f")]]
    + [(h, a, b) for h in LEADS[:2] for a, b in [
        ("P", "H"), ("P_plus", "half"), ("P_plus", "H_plus"), ("P_plus", "x")]])


def name(h, a, b):
    return f"{h}_{a}-vs-{b}"


def locked_predictions(folder, menu, views, root):
    log = load(verify(folder/"seal.json", SEAL))
    must(log["plan"] == PLAN and log["fits"] and log["views"] == VIEWS, "Forecast seal")
    for k, v in log["files"].items():
        verify(folder/k, v)
    for k, v in log["code"].items():
        verify(HERE/k, v)
    verify(menu/"supply.json", SUPPLY)
    rows = verify_menu(root, menu)
    proofs = load(verify(views/"views.json", VIEWS))
    parameters = load(folder/"estimates.json")
    folds = load(folder/"folds.json")
    predictions = index(folder/"predictions.csv", KEY)
    meta = {}
    max_error = 0.
    for tag, digest in proofs["folds"].items():
        y, h = tag.split("-")
        held = [r for r in rows if r["target_utc"][:4] == y and r["lead"] == h]
        cfg = load(verify(views/tag/"fold.json", digest))
        must(folds[tag] == cfg and list(read(verify(views/tag/"test.csv", cfg["test_sha"]))) == held,
             "Inconsistent test inputs")
        for src, applied in zip(held, issue(held, parameters[tag], int(h)), strict=True):
            key = tuple(src[k] for k in KEY)
            r = predictions[key]
            must(tuple(r) == KEY+ARMS and key not in meta, "Forecast schema")
            diffs = [abs(float(r[k])-applied[k]) for k in ARMS]
            must(max(diffs) <= 1e-8 and np.isfinite(diffs).all(), "Forecast not from model")
            max_error = max(max_error, max(diffs))
            if src["pair"] == "0":
                must(all(float(r[k]) == int(src["x"]) for k in ARMS), "Unequal fallback")
            meta[key] = src
    must(len(predictions) == len(meta) == 3012, "Incomplete prediction panel")
    return predictions, meta, max_error


def errors(predictions, meta, truth):
    dates = sorted({t for t, _, _ in predictions})
    days = np.array([datetime.fromisoformat(t).timetuple().tm_yday-1 for t in dates])
    years = np.array([int(t[:4]) for t in dates])
    must(len(dates) == 1004 and list(np.unique(years)) == list(YEARS), "Dates")
    stats, avail, summary = {}, {}, []
    for h in LEADS:
        keys = sorted(k for k in predictions if int(k[1]) == h)
        must([k[0] for k in keys] == dates, "Different keys")
        y = np.array([int(truth[k[0]]["observed"]) for k in keys])
        for a in ARMS:
            x = np.array([float(predictions[k][a]) for k in keys])
            stats[h, a] = np.abs(y-x)
        pair = np.array([meta[k]["pair"] == "1" for k in keys])
        old = np.array([min(int(meta[k][s+"_absent"]) for s in ("old1", "old2")) == 0 for k in keys])
        seen = pair & old
        must(h != 69 or not old.any(), "No older target at 69 h")
        avail[h] = {"calendar":np.ones(len(keys), dtype=bool), "pair":pair, "both":seen}
        discrepant = np.array([int(meta[k]["x"]) != int(truth[k[2][:10]+"T20:00:00Z"]["observed"])
                               for k in keys])
        for period, use in segments(years):
            fields = [s for s in meta[keys[0]] if s.endswith("_absent")]
            counts = {s:sum(int(meta[k][s]) for k, ok in zip(keys, use & pair, strict=True) if ok)
                      for s in fields}
            summary.append(dict(period=period, lead=h, scheduled=int(use.sum()), pair=int((use&pair).sum()),
                                prior=int((use&old).sum()), both=int((use&seen).sum()),
                                revised=int((use&discrepant&pair).sum()), **counts))
    return years, days, stats, avail, summary


def segments(years):
    yield "all", np.ones(len(years), bool)
    for y in YEARS:
        yield str(y), years == y


def contrasts(years, stats, avail):
    results, decomposed = [], []
    for h, a, b in PRIMARY+CHECKS+EXTRA:
        tag = name(h, a, b)
        for period, chosen in segments(years):
            for sample, support in avail[h].items():
                use = chosen & support
                if not use.any():
                    must(sample == "both" and h == 69, "Empty support")
                    continue
                u, v = stats[h, a][use], stats[h, b][use]
                rmse_a, rmse_b = np.sqrt((u**2).mean()), np.sqrt((v**2).mean())
                results.append(dict(contrast=tag, lead=h, update=a, base=b, period=period,
                                    sample=sample, n=len(u), update_mae=float(u.mean()),
                                    base_mae=float(v.mean()), mae=float((u-v).mean()),
                                    pct=float(100*(u-v).mean()/v.mean()), update_rmse=float(rmse_a),
                                    base_rmse=float(rmse_b), rmse=float(rmse_a-rmse_b),
                                    improved=int((u < v).sum()), tied=int((u == v).sum()),
                                    worse=int((u > v).sum())))
                if (h, a, b) in PRIMARY:
                    raw = stats[h, "f"][use]
                    obs = stats[h, "x"][use]
                    np.testing.assert_allclose(u-v, (raw-obs)+(u-raw)-(v-obs), atol=1e-12, rtol=0)
                    decomposed.append(dict(contrast=tag, period=period, sample=sample, n=len(u),
                                           f_minus_x=float((raw-obs).mean()), new_minus_f=float((u-raw).mean()),
                                           base_minus_x=float((v-obs).mean()), increment=float((u-v).mean())))
    return results, decomposed


def intervals(years, days, stats):
    ids = [name(*key) for key in PRIMARY+CHECKS]
    must(len(ids) == len(set(ids)) == 18, "Family")
    values = np.stack([stats[h, a]-stats[h, b] for h, a, b in PRIMARY+CHECKS], axis=1)
    point = values.mean(0)
    for width in (28, 56):
        count, sums, sizes = [], [], []
        for year in YEARS:
            y = years == year
            j = days[y]//width
            sizes.append(int(j.max()+1))
            count.extend(np.bincount(j))
            sums.extend([values[y][j == i].sum(0) for i in range(sizes[-1])])
        W = weights(sizes, 141464)
        draws = (W @ np.array(sums))/(W @ np.array(count))[:, None]
        for tag, sel in [("increments", slice(5)), ("controls", slice(5, 18)), ("all", slice(18))]:
            yield from bands(tag, ids[sel], point[sel], draws[:, sel], width)


def deletions(years, stats):
    for h, a, b in PRIMARY:
        vals = stats[h, a]-stats[h, b]
        rest = (vals.sum()-vals)/(len(vals)-1)
        yield dict(contrast=name(h, a, b), all=float(vals.mean()), delete_day_low=float(rest.min()),
                   delete_day_high=float(rest.max()),
                   **{f"without_{y}":float(vals[years != y].mean()) for y in YEARS})


def score(root, forecasts, menu, views, out):
    preds, meta, dev = locked_predictions(forecasts, menu, views, root)
    years, days, stats, avail, summary = errors(preds, meta, labels(root))
    comparisons, parts = contrasts(years, stats, avail)
    out.mkdir(exist_ok=False, parents=True)
    counts = {}
    for fname, table in [("support", summary), ("comparisons", comparisons), ("identity", parts),
                         ("intervals", intervals(years, days, stats)), ("deletions", deletions(years, stats))]:
        counts[fname] = write(out/(fname+".csv"), table)
    save(out/"radio.json", dict(plan=PLAN, seal=SEAL, keys=len(preds), views=VIEWS,
                                checks=counts, tolerances=dict(prediction=1e-8, identity=1e-12)))
    print("Verified", len(preds), "x", len(ARMS), "max application drift", dev, counts)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for arg in ("menu", "views", "out"):
        p.add_argument(arg, type=Path)
    p.add_argument("--data", type=Path, default=HERE.parent/"radio/data")
    p.add_argument("--forecasts", type=Path, default=HERE/"data/radio")
    a = p.parse_args()
    score(a.data, a.forecasts, a.menu, a.views, a.out)
