"""Second D6 design and same-deadline DAYPRE counterfactual, always holding x fixed."""
from argparse import ArgumentParser
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from estimate import predict
from locked import HERE, KEY, LEADS, YEARS, index, load, locked, must, read, save, sha, verify, write
from score_radio import (
    CHECKS, PRIMARY, errors, locked_predictions, name, segments,
)
from supply import labels
from translate import NOTE, OLD, forecasts
from uncertainty import bands, weights

OFFSET = "3fa5260d87a09e4d2b880c13b5cb7e3f52bc795a21986eb83b8171d05b68f418"
ALT = [(h, "G_plus", "G") for h in LEADS]+[(h,"Q_plus","Q") for h in LEADS[:2]]
OTHER = (ALT+[(h, a, b) for h, a, _ in ALT+PRIMARY for b in ("x","half","trend")]
         + [(h, "f", "x") for h in LEADS])
ROUTES = ("available", "earlier_print")


def offset_predictions(folder, meta):
    verify(HERE/"stability.md", NOTE)
    proof = load(verify(folder/"offset_seal.json", OFFSET))
    must(proof["stability"] == NOTE, "Wrong supplement")
    for f, q in proof["program"].items():
        verify(HERE/f, q)
    for f, q in proof["results"].items():
        verify(folder/f, q)
    estimates = load(folder/"offsets.json")
    extra = index(folder/"translated.csv", KEY)
    must(set(extra) == set(meta), "Incomplete sensitivity")
    for tag, objects in estimates.items():
        year, h = tag.split("-")
        keys = sorted(k for k in meta if k[0][:4] == year and k[1] == h)
        rows = [meta[k] for k in keys]
        for k, d in zip(keys, forecasts(rows, objects), strict=True):
            for model in OLD:
                must(abs(float(extra[k][model])-d[model]) < 1e-8, "Application")
            r = meta[k]
            lag = int(r["lag"+str((int(k[1])+3)//24)])
            extra[k]["trend"] = int(r["x"])-lag*int(r["pair"])/2
    return extra, estimates


def copies(root):
    documents = {}
    current = {}
    for d in read(locked(root, "documents.csv")):
        if d["kind"] == "RSGA" and d["status"] == "ready":
            current[d["origin"]] = d
        if d["kind"] != "DAYPRE" or d["status"] != "ready":
            continue
        issue, wmo = d["issued_utc"], d["archive_utc"]
        must(issue.endswith("00Z") and wmo.endswith("00Z"), "Time precision")
        must(max(issue, wmo)[:-3]+"59Z" == d["eligible_utc"], "DAYPRE eligibility")
        documents[d["doc"]] = d
    library = defaultdict(list)
    for r in read(locked(root, "values.csv")):
        if r["doc"] in documents and r["flux"] and int(r["flux"]) > 0:
            d = documents[r["doc"]]
            library[r["date"]].append({**d, "value":int(r["flux"])})
    return current, library


def alternative(candidates, stop, print_before):
    entries = [d for d in candidates if d["eligible_utc"] <= stop
               and (not print_before or d["issued_utc"] < print_before)]
    if not entries:
        return None
    latest = max((d["issued_utc"],d["archive_utc"]) for d in entries)
    tied = [r for r in entries if (r["issued_utc"],r["archive_utc"]) == latest]
    if len({r["value"] for r in tied}) != 1:
        return None
    return min(tied,key=lambda r:r["doc"])


def substitutes(root, meta, estimates, extra):
    # No verification labels here. Changing the route does not change the training history.
    current, by_target = copies(root)
    trace, records = [], {}
    for route in ROUTES:
        for year in YEARS:
            for h in LEADS:
                keys = sorted(k for k in meta if k[0][:4] == str(year) and k[1] == str(h))
                fold = estimates[f"{year}-{h}"]
                cases, rows = [], []
                for k in keys:
                    r = meta[k]
                    origin = k[2][:10]
                    x, inc = int(r["x"]), int(r["step"])
                    pair = r["pair"] == "1"
                    issue = current[origin]["issued_utc"] if pair else ""
                    # Without a qualifying RSGA issue no earlier-print cutoff is defined.
                    q = (alternative(by_target[k[0][:10]], k[2], issue if route == "earlier_print" else "")
                         if pair or route == "available" else None)
                    status = ("no_pair" if not pair else "absent" if q is None else
                              "equal" if q["value"] == x+inc else "different")
                    same = bool(pair and q is not None)
                    act = dict(route=route,target=k[0][:10],lead=h,stop=k[2],issue=issue,
                               status=status, daypre=q["doc"] if q else "",
                               daily_print=q["issued_utc"] if q else "",
                               eligible=q["eligible_utc"] if q else "",
                               same_issue=int(same and q["issued_utc"] == issue),
                               same_origin=int(same and q["origin"] == origin),
                               x=x, f=x+inc, daily=q["value"] if q else "")
                    cases.append(act)
                    rows.append({**r,"step":str(q["value"]-x if same else 0)})
                for k, case in zip(keys,cases,strict=True):
                    case["direct"] = case["daily"] if case["status"] in ("equal","different") else case["x"]
                for tag in ("G", "Q"):
                    vals = predict(rows, fold[tag+"_plus"])
                    for k, case, val in zip(keys,cases,vals,strict=True):
                        if case["status"] in ("no_pair","absent"):
                            val = float(extra[k][tag])
                        val = round(float(val),10)
                        if case["status"] == "equal":
                            must(abs(val-float(extra[k][tag+"_plus"])) < 1e-8, "Nonzero equal route")
                            val = float(extra[k][tag+"_plus"])
                        case[tag+"_plus"] = val
                trace.extend(cases)
                records[route,year,h] = cases
    return trace, records


def route_effects(records, truth):
    for route in ROUTES:
        for h in LEADS:
            rows = [r for year in YEARS for r in records[route,year,h]]
            yr = np.array([int(r["target"][:4]) for r in rows])
            typed = np.array([r["status"] for r in rows])
            for period, use in segments(yr):
                n = int(use.sum())
                for state in ("all","no_pair","absent","equal","different"):
                    select = use if state == "all" else use & (typed == state)
                    chosen = [r for r, ok in zip(rows, select, strict=True) if ok]
                    labels_y = np.array([int(truth[r["target"]+"T20:00:00Z"]["observed"]) for r in chosen])
                    for arm in (["direct","G_plus","Q_plus"] if h != 69 else ["direct","G_plus"]):
                        first = np.array([float(r["rsga_"+arm]) for r in chosen])
                        second = np.array([float(r[arm]) for r in chosen])
                        gap = np.abs(first-labels_y)-np.abs(second-labels_y)
                        if state in ("no_pair","equal"):
                            must(not np.any(gap), "Expected tie")
                        yield dict(route=route, lead=h, period=period, group=state, arm=arm,
                                   calendar=n, n=len(chosen), has_daily=sum(bool(r["daypre"]) for r in chosen),
                                   same_issue=sum(r["same_issue"] for r in chosen),
                                   same_origin=sum(r["same_origin"] for r in chosen),
                                   rsga_mae=float(np.abs(first-labels_y).mean()) if len(gap) else "",
                                   other_mae=float(np.abs(second-labels_y).mean()) if len(gap) else "",
                                   sum_sfu=float(gap.sum()), part_sfu=float(gap.sum()/n))


def paired(days, years, scores):
    contrasts_all = OTHER+PRIMARY+CHECKS
    ids = [name(*c) for c in contrasts_all]
    must(len(OTHER) == 38 and len(ids) == 56 and len(set(ids)) == len(ids), "Contrast definitions")
    panel = np.column_stack([scores[h,a]-scores[h,b] for h,a,b in contrasts_all])
    for width in (28,56):
        indices = (years-2024)*((365//width)+1)+days//width
        freq = np.bincount(indices)
        must(freq.min() > 0, "Missing blocks")
        block = np.zeros((len(freq),len(ids)))
        np.add.at(block,indices,panel)
        counts = [len(np.unique(indices[years == year])) for year in YEARS]
        w = weights(counts,141464)
        draws = (w@block)/(w@freq)[:,None]
        for code, n in [("stress",38), ("combined",56)]:
            yield from bands(code, ids[:n], panel[:,:n].mean(0), draws[:,:n], width)


def compare(years, scores, availability):
    for h,a,b in OTHER:
        for period, use in segments(years):
            for scope, mask in availability[h].items():
                m = use & mask
                if h == 69 and scope == "both":
                    must(not m.any(), "Inapplicable support")
                    continue
                u,v = scores[h,a][m], scores[h,b][m]
                yield dict(contrast=name(h,a,b), sample=scope, period=period, n=len(u),
                           new=float(u.mean()), base=float(v.mean()), diff=float((u-v).mean()),
                           pct=float(100*(u-v).mean()/v.mean()), rmse_new=float(np.sqrt(np.mean(u*u))),
                           rmse_base=float(np.sqrt(np.mean(v*v))))


def influence(years, scores):
    for h,a,b in OTHER+PRIMARY:
        v = scores[h,a]-scores[h,b]
        avg = (v.sum()-v)/(len(v)-1)
        def stamp(i):
            return str(date(2024,1,1)+timedelta(days=int(i)))
        yield dict(contrast=name(h,a,b), all=float(v.mean()),
                   delete_min=float(avg.min()), delete_max=float(avg.max()),
                   worst_day=stamp(v.argmax()), best_day=stamp(v.argmin()),
                   **{f"without_{y}":float(v[years != y].mean()) for y in YEARS})


def scales(meta, views, parameters, extra):
    for y in YEARS:
        for h in LEADS:
            tag = f"{y}-{h}"
            train = list(read(views/tag/"train.csv"))
            test = [m for k,m in meta.items() if k[0][:4]==str(y) and int(k[1])==h and m["pair"]=="1"]
            def stats(arr):
                x = np.array([int(a["x"]) for a in arr])
                return float(x.mean()), float(x.std())
            mt, st = stats(train)
            mu, su = stats(test)
            def beta(model, col):
                obj = (extra if model in OLD else parameters)[tag][model]
                if col not in obj["names"]:
                    return 0.
                k = obj["names"].index(col)
                return float(obj["coef"][k]/obj["scale"][k])
            yield dict(year=y,lead=h,train_n=len(train),train_mean=mt,train_sd=st,
                       test_n=len(test),test_mean=mu,test_sd=su,
                       H_x=beta("H","x"),H_plus_x=beta("H_plus","x"),
                       H_step=beta("H_plus","step"),G_step=beta("G_plus","step"))


def run(root, menu, views, original, translated, out):
    pred, meta, _ = locked_predictions(original, menu, views, root)
    extra, estimates = offset_predictions(translated, meta)
    trace, records = substitutes(root, meta, estimates, extra)
    for case in trace:
        k = (case["target"]+"T20:00:00Z", str(case["lead"]), case["stop"])
        case["rsga_direct"] = int(pred[k]["f"])
        for t in ("G_plus", "Q_plus"):
            case["rsga_"+t] = float(extra[k][t])
    out.mkdir(exist_ok=False, parents=True)
    count = write(out/"routes.csv", trace)
    proof = dict(plan=NOTE, offset=OFFSET, routes=sha(out/"routes.csv"), rows=count)
    must(count==6024, "Two route schedules")
    save(out/"route_seal.json", proof)
    truth = labels(root)
    years, days, error, masks, _ = errors(pred,meta,truth)
    for h in LEADS:
        keys = sorted(k for k in meta if k[1] == str(h))
        for arm in (*OLD, "trend"):
            error[h,arm] = np.array([abs(float(extra[k][arm])-int(truth[k[0]]["observed"])) for k in keys])
    counts = {}
    for k, rows in [("scores",compare(years, error, masks)), ("intervals",paired(days, years, error)),
                    ("influence",influence(years,error)), ("route_parts",route_effects(records,truth)),
                    ("levels",scales(meta,views,load(original/"estimates.json"),estimates))]:
        counts[k] = write(out/(k+".csv"), rows)
    save(out/"stress.json", dict(sensitivity=NOTE, forecasts=OFFSET, counts=counts))
    print("Offset and channel verification", count, counts)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for arg in ("menu","views","out"):
        p.add_argument(arg, type=Path)
    p.add_argument("--data", type=Path, default=HERE.parent/"radio/data")
    p.add_argument("--forecasts", type=Path, default=HERE/"data/radio")
    p.add_argument("--offset", type=Path, default=HERE/"data/radio")
    a = p.parse_args()
    run(a.data,a.menu,a.views,a.forecasts,a.offset,a.out)
