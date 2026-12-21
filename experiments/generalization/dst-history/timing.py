"""Post hoc temporal controls for unchanged D2 calendars and forecasts."""
import argparse
import json
from pathlib import Path

import numpy as np
from archives import ERAS,require,table,save,digest,records
from scores import read_panel,by_year
from check_metrics import draws_by_year

DESIGN = "c00a66305c78c35af06e8275f82076d8b527bd96fc750969167370e069c67f39"


def timing(y,complete,years,ids,threshold):
    severe = y<=threshold
    incomplete = ~complete
    total = int((severe&incomplete).sum())
    pmf = np.array([1.])
    expectation = 0.
    offsets = 0
    for yr in sorted(set(years)):
        # For each cycle shift k, count t where y[t] is severe and gap[t-k]=1.
        active = years==yr
        gap = incomplete[active].astype(float)
        events = severe[active].astype(float)
        n = len(gap)
        expectation += float(gap.mean()*events.sum())
        offsets += n
        idx = (np.flatnonzero(events)[:,None]-np.arange(n)[None,:])%n
        counts = gap[idx].sum(axis=0).astype(int)
        corr = np.fft.ifft(np.fft.fft(events)*np.conjugate(np.fft.fft(gap))).real
        np.testing.assert_allclose(corr,counts,atol=1e-7,rtol=0)
        pmf = np.convolve(pmf,np.bincount(counts)/n)
    require(abs(pmf.sum()-1)<1e-10 and abs(pmf@np.arange(len(pmf))-expectation)<1e-9,
            "Timing-reference mean")
    periods = np.unique(ids[severe])
    require((periods>=0).all(),"Failed to identify an episode")
    largest = min(periods,key=lambda k:(-int(np.count_nonzero(severe&incomplete&(ids==k))),k))
    concentration = int(np.count_nonzero(severe&incomplete&(ids==largest)))
    remaining = severe&(ids!=largest)
    low,high = np.searchsorted(pmf.cumsum(),[.025,.975])
    info = dict(threshold=threshold,severe=int(severe.sum()),actual=total,expected=expectation,
                low=int(low),high=int(high),mass_at_or_above=float(pmf[total:].sum()),
                largest_event_exclusions=concentration,share=concentration/total if total else None,
                remaining_severe=int(remaining.sum()),remaining_exclusions=int((remaining&incomplete).sum()),
                offsets_checked=offsets)
    return info,pmf.tolist()


def contrast(y,comp,pred,years):
    # Strict service with persistence vs. Ridge. Preserve the same draws across both denominators.
    loss = (pred-y[:,None])**2
    all_dates = np.ones_like(comp)
    point = []
    draws = []
    audit = []
    for keep in (comp,all_dates):
        x,z = loss[:,1],loss[:,4]
        point.append(float(np.sqrt(x[keep].mean())-np.sqrt(z[keep].mean())))
        sample = by_year(loss,keep,years)[0][:,3]
        draws.append(sample)
        ref = draws_by_year(np.column_stack([x*keep,z*keep,keep]),years)[0]
        independent = np.sqrt(ref[:,0]/ref[:,2])-np.sqrt(ref[:,1]/ref[:,2])
        np.testing.assert_allclose(sample,independent,rtol=0,atol=1e-7)
        audit.append(float(np.max(np.abs(sample-independent))))
    changes = draws[1]-draws[0]
    q = np.quantile(changes,[.025,.975])
    a = np.quantile(draws[0],[.025,.975])
    b = np.quantile(draws[1],[.025,.975])
    difference = loss[:,1]-loss[:,4]
    return dict(shared=int(comp.sum()),all=len(y),direct=point[0],direct_lo=a[0],direct_hi=a[1],
                service=point[1],service_lo=b[0],service_hi=b[1],
                change=point[1]-point[0],lo=q[0],hi=q[1],
                complete_mse_mass=float(difference[comp].sum()/len(y)),
                partial_mse_mass=float(difference[~comp].sum()/len(y)),max_draw_difference=max(audit))


def run(early,recent,out,grid):
    require(digest(Path(__file__).with_name("timing-design.md"))==DESIGN,"Timing plan changed")
    s = json.loads((out/"scoring.json").read_bytes())
    seal = out/"forecast-seal.json"
    require(digest(seal)==s["forecasts_sha256"] and digest(out/"summary.csv")==s["outputs"]["summary.csv"],
            "Changed study")
    hashes = json.loads(seal.read_bytes())["files"]
    counts,gaps,pmf = [],[],{}
    for era,folder in zip(ERAS,(early,recent)):
        file = era+"-forecasts-local.csv"
        require(digest(out/file)==hashes[file],"Changed forecast")
        y,c,pred,year,ids,_,_ = read_panel(folder,out,era,grid)
        for threshold in (-100,-200):
            row,prob = timing(y,c,year,ids,threshold)
            counts.append(dict(era=era,**row))
            pmf[era+"_"+str(-threshold)] = prob
        item = contrast(y,c,pred,year)
        ref = next(r for r in records(out/"summary.csv") if r["era"]==era and r["contrast"]=="strict_ridge"
                   and r["subset"]=="all")
        np.testing.assert_allclose([item[k] for k in ("service","service_lo","service_hi","direct")],
                                   [float(ref[k]) for k in ("gap","lo","hi","direct_gap")],rtol=0,atol=1e-8)
        gaps.append(dict(era=era,**item))
    table(out/"rotations.csv",counts)
    table(out/"denominator.csv",gaps)
    save(out/"rotation-histograms.json",dict(design=DESIGN,description="Probability by overlap count from zero",
                                            probabilities=pmf))
    print("Four temporal controls and two paired denominator checks passed.")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("early","recent","out","grid"):
        p.add_argument("--"+k,type=Path,required=True)
    run(**vars(p.parse_args()))
