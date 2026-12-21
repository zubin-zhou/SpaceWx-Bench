"""Additional D2 checks. Build loss sums by amount of measured wind, and score dependence."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import numpy as np

from locked import HERE, load, must, save, sha, verify, write
from score_storm import PERIODS, TARGETS, TREE
from uncertainty import bands, weights

SUPPORT = "a7b41ab2497cab58344b14eb9866492e2b09c97001741a25728cc1ec7201ed2e"
BINS = ["0","1-24","25-48","49-72","73-95","96"]
SAMPLES = ["complete","any_gap","gap_some_wind_both","gap_no_wind_one_or_both",
           "gap_vector_both","gap_no_vector_one_or_both","gap_18_vectors_both","gap_lt18_one_or_both",
           "with_18_vectors_both", "with_vector_both", "with_any_scalar_both","all"]


def rebuild(args):
    # Independent aggregation of the published row generator and label functions.
    # This path can also cross-check tree.npy, which builds its own clock and labels.
    verify(args.refresh/"windows.py","974eb7e258073162175e119c02fd8b1a8d7756c25cd4b7402acfa69e62b15ea1")
    sys.path.insert(0, str(args.refresh.resolve()))
    import windows as win
    from tree_cells import CALS, MODELS, frozen

    orig = np.load(verify(args.tree, TREE), allow_pickle=False)
    years = load(verify(args.refresh/"data/panel/clocks.json", CALS))
    seals = load(verify(args.refresh/"data/panel/seals.json", MODELS))
    args.first = 1975
    x, k = win.archive(args)
    n = args.last-1974
    # n, E, O, D-W on E and O, number of full vectors for old and new wind.
    table = np.zeros((n, 14, 6, 6, 7), dtype="<f8")
    checks = np.zeros((n, 14, len(SAMPLES), 7), dtype="<f8")
    maximum = 0.
    for year in range(1975, args.last+1):
        j = year-1975
        _, t, _ = win.grid(year)
        p, _ = frozen(args.fitted, years[str(year)], seals[f"fitted/{year}"], year)
        z = win.history(x, t)
        labels = win.labels(x, k, t)[:, 2:]
        block = (t-win.hour(year))//(24*28)
        loss = (p - labels[:,None,:])**2
        recent = np.any(z[:,0,-24:] <= -50,axis=1)
        outcomes = np.where(labels[:,0] == 1,1,2*labels[:,1]).astype(int)
        cover = np.isfinite(z[:,1:,24:]).reshape(len(z),4,2,24)
        scalar = cover.sum((1,3))
        full = cover.all(1).sum(2)
        complete = (scalar == 96).all(1)
        status = 2*(scalar[:,0] == 96)+(scalar[:,1] == 96)
        must(np.array_equal(status == 3, complete), "Vector identity")
        group = np.ravel_multi_index((block, status, recent.astype(int), outcomes), (14,4,2,3))
        expected = np.column_stack([np.bincount(group, weights=v, minlength=336)
                                   for v in [np.ones(len(z)),*loss.reshape(len(z),4).T]]).reshape(14,4,2,3,5)
        gap = float(np.max(np.abs(expected-orig[j])))
        must(gap < 1e-8, "Published labels or wind counts disagree")
        maximum = max(maximum,gap)
        bins = np.searchsorted([0,24,48,72,95,96], scalar,side="left")
        values = np.column_stack([np.ones(len(t)),labels,loss[:,0]-loss[:,1],full])
        np.add.at(table[j], (block,bins[:,0],bins[:,1]), values)
        any_wind = (scalar > 0).all(1)
        vector = (full > 0).all(1)
        rich = (full >= 18).all(1)
        choices = [complete, ~complete, ~complete & any_wind, ~any_wind, ~complete & vector, ~vector,
                   ~complete & rich, ~rich, rich, vector, any_wind, np.ones(len(t),bool)]
        for col, mask in enumerate(choices):
            np.add.at(checks[j,:,col], block[mask], values[mask])
    args.out.mkdir(exist_ok=False,parents=True)
    hashes = {}
    for stem, array in [("wind",table),("vector",checks)]:
        path = args.out/(stem+".npy")
        with path.open("xb") as f:
            np.save(f,array,allow_pickle=False)
        hashes[stem] = sha(path)
    receipt = dict(design=SUPPORT, inputs=TREE, tree_discrepancy=maximum, last=args.last,
                   labels=SAMPLES,bins=BINS, hashes=hashes, code=sha(Path(__file__)),
                   first=1975, rows=int(table[...,0].sum()))
    save(args.out/"wind.json",receipt)
    print(hashes,"max tree sum discrepancy",maximum)


def load_data(data):
    gr = load(data/"wind.json")
    must(gr["design"] == SUPPORT and gr["last"] == 2026 and gr["labels"] == SAMPLES
         and gr["bins"] == BINS and gr["inputs"] == TREE, "Wrong support design")
    def open_array(name):
        return np.load(verify(data/(name+".npy"),gr["hashes"][name]),allow_pickle=False)
    severity = open_array("wind")
    check = open_array("vector")
    tree = np.load(verify(data/"tree.npy", TREE), allow_pickle=False)
    observed = tree.sum((2,3))
    total = severity.sum((2,3))
    np.testing.assert_allclose(total[:,:,:5], np.stack([
        observed[...,0].sum(2),observed[:,:,1,0],observed[:,:,1:,0].sum(2),
        (observed[...,1]-observed[...,3]).sum(2),(observed[...,2]-observed[...,4]).sum(2)],
        axis=-1),rtol=0,atol=1e-8)
    np.testing.assert_allclose(check[:,:,0],severity[:,:,5,5],atol=1e-8,rtol=0)
    np.testing.assert_allclose(check[:,:,-1],total,atol=1e-8,rtol=0)
    for col in [2,4,6]:
        np.testing.assert_allclose(check[:,:,col:col+2].sum(2),check[:,:,1],atol=1e-8,rtol=0)
        np.testing.assert_allclose(check[:,:,11-col//2],check[:,:,0]+check[:,:,col],rtol=0,atol=1e-8)
    return severity,check


def results(table,checks):
    for label in ("1975-2025","1975-1996","1997-2025","2026-prefix"):
        rows = table[PERIODS[label]]
        subsets = checks[PERIODS[label]]
        if label == "2026-prefix":
            rows, subsets = rows[:,:10], subsets[:,:10]
        den = int(rows[...,0].sum())
        choices = [(a,b,"joint",rows[:,:,k,i]) for k,a in enumerate(BINS) for i,b in enumerate(BINS)]
        choices += [("all",b,"new",rows[:,:,:,i].sum(2)) for i,b in enumerate(BINS)]
        choices += [("any","any",s,subsets[:,:,i]) for i,s in enumerate(SAMPLES)]
        for old,new,tag,values in choices:
            matrix = values.reshape(-1,7)
            count = matrix[:,0]
            n = int(count.sum())
            for j,event in enumerate(TARGETS):
                diffs = matrix[:,3+j]*1000
                valid = n-count > 0
                loo = (diffs.sum()-diffs[valid])/(n-count[valid])
                yield dict(period=label, old=old, new=new, sample=tag,event=event, n=n,
                           populated=int((count>0).sum()), total_blocks=len(count),
                           prevalence=float(matrix[:,1+j].sum()/n) if n else "",
                           mean_old_hours=float(matrix[:,5].sum()/n) if n else "",
                           mean_new_hours=float(matrix[:,6].sum()/n) if n else "",
                           sum_D_minus_W=float(diffs.sum()/1000),
                           contribution=float(diffs.sum()/den), gap=float(diffs.sum()/n) if n else "",
                           delete_low=float(loo.min()) if valid.all() else "",
                           delete_high=float(loo.max()) if valid.all() else "")


def inference(checks):
    for width in (28,56):
        block = checks.reshape(52,-1,width//28,len(SAMPLES),7).sum(2)
        rows = [block[i,:10*28//width] if i == 51 else block[i] for i in range(52)]
        p = weights([len(z) for z in rows],141463)
        keys, est, samples, flags = [], [], [], []
        for period in ("1975-1996","1997-2025","2026-prefix"):
            use = PERIODS[period]
            r = np.concatenate(rows[use])
            x = p[:,sum(len(z) for z in rows[:use.start or 0]):sum(len(z) for z in rows[:use.stop])]
            for i in (11,0,1):
                support = r[:,i,0]
                count = x@support
                valid = (support > 0).sum() >= 2 and np.all(count > 0)
                for j,event in enumerate(TARGETS):
                    tag = f"{period}_{SAMPLES[i]}_{event}"
                    if valid:
                        numer = r[:,i,3+j]*1000
                        keys.append(tag)
                        est.append(numer.sum()/support.sum())
                        samples.append((x@numer)/count)
                    flags.append(dict(width=width, contrast=tag, populated=int(np.sum(support>0)),
                                      blocks=len(support), zero_draws=int(np.sum(count==0)),
                                      included=int(valid)))
        yield from (("support",r) for r in flags)
        yield from (("intervals",r) for r in bands("period",keys,est,np.column_stack(samples),width))


def score(data, out):
    severity, check = load_data(data)
    out.mkdir(exist_ok=False,parents=True)
    intervals = list(inference(check))
    sizes = {"severity":write(out/"severity.csv",results(severity,check))}
    for key in ("support","intervals"):
        sizes[key] = write(out/(key+".csv"),(v for nm,v in intervals if nm==key))
    print("Wind support", sizes)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("rebuild","score"))
    p.add_argument("out",type=Path)
    p.add_argument("--data",type=Path,default=HERE/"data")
    p.add_argument("--tree",type=Path,default=HERE/"data/tree.npy")
    p.add_argument("--refresh",type=Path,default=HERE.parent/"refresh")
    p.add_argument("--last",type=int,choices=(2025,2026),default=2026)
    for arg in ("fitted","early","middle","extra","late"):
        p.add_argument("--"+arg,type=Path)
    a = p.parse_args()
    verify(HERE/"support.md",SUPPORT)
    if a.mode == "rebuild":
        rebuild(a)
    else:
        score(a.data,a.out)
