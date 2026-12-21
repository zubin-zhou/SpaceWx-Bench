"""Couple predictions at the report origin, then audit the printed-number sensitivity."""
from argparse import ArgumentParser
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from locked import HERE, LEADS, YEARS, must, save, verify, write
from score_radio import CHECKS, PRIMARY, errors, locked_predictions, name, segments
from stress_radio import OTHER, alternative, copies, offset_predictions
from supply import labels
from uncertainty import bands, weights
from wind_support import SUPPORT


def origin_intervals(stamps, errors_by_arm):
    # Some single bulletin dates contribute to three different target dates.
    first = date(2024,1,1)
    last = max(max(t) for t in stamps.values())
    for width in (28,56):
        sizes = [(date(y,12,31)-date(y,1,1)).days//width+1 for y in YEARS[:-1]]
        sizes.append((last-date(2026,1,1)).days//width+1)
        w = weights(sizes,141464)
        def group(t):
            t = max(t,first)
            return sum(sizes[:t.year-2024])+(t-date(t.year,1,1)).days//width
        keys = {h:np.array([group(t) for t in dates]) for h,dates in stamps.items()}
        spec = OTHER+PRIMARY+CHECKS
        ids = [name(*d) for d in spec]
        panel = np.stack([errors_by_arm[h,a]-errors_by_arm[h,b] for h,a,b in spec], axis=1)
        freq = np.column_stack([np.bincount(keys[h],minlength=sum(sizes)) for h in LEADS])
        must(np.all(freq.sum(0) == 1004), "Origin calendar")
        counts = w@freq
        must(counts.min() > 0, "No dates")
        loss = np.stack([np.bincount(keys[h],weights=panel[:,j],minlength=sum(sizes))
                         for j,(h,a,b) in enumerate(spec)],axis=1)
        draws = (w@loss)/counts[:,[LEADS.index(h) for h,a,b in spec]]
        yield from bands("origin", ids, panel.mean(0), draws, width, unit="origin_day")


def screens(root, meta, truth):
    _, library = copies(root)
    for h in LEADS:
        keys = sorted(k for k in meta if int(k[1]) == h)
        cases = []
        for k in keys:
            target,_,cut = k
            x = int(meta[k]["x"])
            pair = meta[k]["pair"] == "1"
            f = x+int(meta[k]["step"])
            options = library[target[:10]]
            usual = alternative(options,cut,"")
            screened = alternative([d for d in options if 50 <= d["value"] < 1000],cut,"")
            y = int(truth[target]["observed"])
            def error(item):
                alternative_value = item["value"] if pair and item else x
                return abs(f-y)-abs(alternative_value-y)
            cases.append([int(pair),int(pair and not 50<=f<1000),int(usual != screened),
                          int(pair and usual != screened),int(pair and usual != screened
                                                             and screened is not None),
                          error(usual),error(screened)])
        years = np.array([int(k[0][:4]) for k in keys])
        for period,use in segments(years):
            cols = np.asarray(cases,dtype=int)[use].sum(axis=0)
            n = int(use.sum())
            must(cols[1] == 0, "Unexpected screened RSGA. A new analysis is required.")
            yield dict(period=period,lead=h,n=n,pair=int(cols[0]),rsga_screened=int(cols[1]),
                       daypre_changed=int(cols[2]),changed_on_pair=int(cols[3]),
                       reselected_on_pair=int(cols[4]),raw_sum=int(cols[5]), screened_sum=int(cols[6]),
                       raw=float(cols[5]/n), screened=float(cols[6]/n))


def run(root,menu,views,original,translated,out):
    verify(HERE/"support.md",SUPPORT)
    preds,meta,_ = locked_predictions(original,menu,views,root)
    extra,_ = offset_predictions(translated,meta)
    truth = labels(root)
    _,_,err,_,_ = errors(preds, meta, truth)
    stamps = {}
    for h in LEADS:
        keys = sorted(k for k in meta if k[1] == str(h))
        stamps[h] = [date.fromisoformat(k[2][:10]) for k in keys]
        for arm in ("G","G_plus","Q","Q_plus","trend"):
            err[h,arm] = np.array([abs(float(extra[k][arm])-int(truth[k[0]]["observed"])) for k in keys])
    must(min(stamps[69]) == date(2023,12,29) and max(stamps[21]) == date(2026,9,29), "Origins")
    out.mkdir(exist_ok=False,parents=True)
    count = write(out/"origin.csv",origin_intervals(stamps,err))
    checks = write(out/"screen.csv",screens(root,meta,truth))
    save(out/"design.json",dict(support=SUPPORT, origin=count, filters=checks))
    print("Origin resampling",count,"screened comparisons",checks)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for arg in ("menu","views","out"):
        p.add_argument(arg,type=Path)
    p.add_argument("--data",type=Path,default=HERE.parent/"radio/data")
    p.add_argument("--forecasts",type=Path,default=HERE/"data/radio")
    p.add_argument("--offset",type=Path,default=HERE/"data/radio")
    a = p.parse_args()
    run(a.data,a.menu,a.views,a.forecasts,a.offset,a.out)
