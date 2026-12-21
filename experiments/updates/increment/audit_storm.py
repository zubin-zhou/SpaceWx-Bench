"""Reconstruct D2 results by a second path, starting from disjoint loss cells."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from review import Reviewer, by, check, draws, rows, verify_bands

STATES = ("quiet","entry","occupied_no_entry")
TASKS = ("entry","occupancy")
LEARNERS = ("tree","linear","attention")
CLASSES = {"complete":3, "old_gap":1, "new_gap":2, "both_gap":0}
MODES = ("all", "complete", "any_gap", "gap_minus_complete")
DATES = np.arange(1975,2027)


def years(group):
    a,b = (2026,2026) if group == "2026-prefix" else (
        tuple(map(int,group.split("-"))) if "-" in group else (int(group),int(group)))
    return (DATES >= a) & (DATES <= b)


def choose(label):
    flags = np.arange(8)%4
    if label=="all":
        return np.ones(8,dtype=bool)
    if label=="any_gap":
        return flags != 3
    return flags == CLASSES[label]


def checked(path, expected):
    check(sha256(path.read_bytes()).hexdigest()==expected,"File digest "+path.name)
    return np.load(path,allow_pickle=False)


def entry(a, s, events, loss, out):
    table = rows(out/"risks.csv")
    check(len(by(table,"period learner sample event"))==2088,"Risk coverage")
    for r in table:
        years_mask, conditional = years(r["period"]),choose(r["sample"])
        m = LEARNERS.index(r["learner"])
        j = TASKS.index(r["event"])
        n = int(s[years_mask][:,conditional].sum())
        hits = int(events[years_mask][:,conditional,j].sum())
        d,w = loss[years_mask][:,conditional,m,:,j].sum((0,1))
        ref = DATES == 2026 if r["period"]=="2026-prefix" else DATES < 2026
        pooled = loss[ref,: ,m,:,j].sum((0,1))
        den = s[ref].sum()
        a.test("risks",r,n=n,positives=hits,prevalence=hits/n if n else "",
               loss_D=d/n if n else "",loss_W=w/n if n else "",
               diff_1000=1000*(d-w)/n if n else "",sum_D_minus_W=d-w,
               contribution_1000=(d-w)*1000/den,net_share=(d-w)/(pooled[0]-pooled[1]))


def samples(a, c, out):
    table = rows(out/"case_mix.csv")
    check(len(by(table,"period sample recent_D outcome event"))==504,"Missing components")
    for r in table:
        k = TASKS.index(r["event"])
        f = c[years(r["period"])]
        use = f[:,:,choose(r["sample"])[:4],int(r["recent_D"]),STATES.index(r["outcome"])]
        n = int(use[...,0].sum())
        v = (use[...,k+1].sum()-use[...,k+3].sum())*1000
        a.test("case_mix",r,n=n,point_1000=v/n if n else "",contribution_1000=v/f[...,0].sum())


def estimable(a, count, diff, c, out):
    r1 = rows(out/"mix.csv")
    check(len(by(r1,"change event learner"))==14,"Composition coverage")
    for r in r1:
        k = TASKS.index(r["event"])
        m = LEARNERS.index(r["learner"])
        typ = r["change"]
        if typ == "gap_by_event":
            data = c[:51].sum((0,1,3))
            t = np.stack([data[-1],data[:-1].sum(0)])
            freq = t[:,:,0]
            num = (t[:,:,1+k]-t[:,:,3+k])*1000
        else:
            cells = ["complete","any_gap"] if typ=="era_binary" else (
                ["both_gap","old_gap","new_gap","complete"])
            freq,num = [],[]
            for group in ["1975-1996","1997-2025"]:
                freq.append([count[years(group)][:,choose(z)].sum() for z in cells])
                num.append([diff[years(group)][:,choose(z),m,k].sum() for z in cells])
            freq,num = np.array(freq),np.array(num)
        check(freq.min()>0,"Composition support")
        w = freq/freq.sum(1)[:,None]
        g = num/freq
        shift = w[1]-w[0]
        within = g[1]-g[0]
        x,y = num.sum(1)/freq.sum(1)
        a.test("mix",r,cells=len(w[0]),supported=1,first_n=int(freq[0].sum()),second_n=int(freq[1].sum()),
               first=x,second=y,change_1000=y-x,mix_first=np.dot(shift,g[0]),mix_second=np.dot(shift,g[1]),
               composition=np.dot(shift,np.mean(g,axis=0)),within=np.dot(within,np.mean(w,axis=0)),
               at_first_mix=w[0]@within,at_second_mix=w[1]@within)
    matched = rows(out/"matched.csv")
    check(len(by(matched,"period event learner match"))==30,"Missing matched sample")
    for r in matched:
        m,k = LEARNERS.index(r["learner"]),TASKS.index(r["event"])
        x,y,raw,lens,totals,means = [],[],[],[],[],[]
        for label in ("complete","any_gap"):
            keep = years(r["period"])
            if r["match"]=="year":
                n = count[keep][:,choose(label)].sum(1)
                v = diff[keep][:,choose(label),m,k].sum(1)
            else:
                part = c[keep][:,:,choose(label)[:4]].sum((1,2))
                if r["match"]=="year_outcome":
                    part = part.sum(1)
                n = part[...,0].ravel()
                v = (part[...,1+k]-part[...,3+k]).ravel()*1000
            x.append(n)
            y.append(v)
        good = np.minimum(*x)>0
        w = np.add(*x)[good]
        for n,v in zip(x,y,strict=True):
            totals.append(int(n.sum()))
            lens.append(int(n[good].sum()))
            raw.append(v[good].sum()/n[good].sum())
            means.append(np.average(v[good]/n[good],weights=w))
        a.test("matched",r,cells=len(good),common=good.sum(),n_complete=totals[0],n_gap=totals[1],
               used_complete=lens[0],used_gap=lens[1],raw=raw[1]-raw[0],complete=means[0],gap=means[1],
               adjusted=means[1]-means[0])


def calendar_check(a, n, dif, tree, out, support):
    table = rows(out/"intervals.csv")
    check(len(by(table,"width contrast"))==42,"Missing intervals")
    omitted = by(rows(out/"deleted.csv"),"contrast omitted")
    check(len(omitted)==1224,"Missing year deletions")
    year_weights = np.vstack([np.ones((1,51)),np.ones((51,51))-np.identity(51),draws([51],141324)])
    obs, sim = {}, {}
    for m, learner in enumerate(LEARNERS):
        for j, task in enumerate(TASKS):
            stats = {}
            for label in MODES:
                if label=="gap_minus_complete":
                    value = stats["any_gap"]-stats["complete"]
                else:
                    use = choose(label)
                    numer = dif[:51,use,m,j].sum(1)
                    den = n[:51,use].sum(1)
                    value = (year_weights@numer)/(year_weights@den)
                stats[label]=value
                tag = f"{label}_{learner}_{task}"
                obs[tag],sim[tag] = value[0],value[52:]
                for i,yr in enumerate(DATES[:51]):
                    a.test("deleted",omitted[tag,str(yr)],estimate=value[1+i])
    verify_bands(a,table,obs,sim,"annual",1,"year","annual")
    flags = by(rows(support/"support.csv"),"width contrast")
    periods = rows(support/"intervals.csv")
    check(len(flags)==36 and len(by(periods,"width contrast"))==36,"Period family")
    for width in (28,56):
        count = 14*28//width
        sizes = [count]*51+[count-4*28//width]
        # Reuse the first 51 years for both families. Ignore four padded prefix bins.
        wt = draws(sizes,141463)
        wt = np.vstack([np.ones((1,wt.shape[1])),wt])
        sample = np.concatenate([tree[i,:10] if i==51 else tree[i] for i in range(52)],axis=0)
        if width==56:
            sample = sample[::2]+sample[1::2]
        groupkeys = np.repeat(DATES, sizes)
        full, periods_by_key = {}, {}
        for group in ("1975-2025", "1975-1996","1997-2025","2026-prefix"):
            pick = np.isin(groupkeys,DATES[years(group)])
            x = wt[:,pick]
            for label in ("complete","any_gap","all"):
                dat = sample[pick][:,choose(label)[:4]].sum((1,2,3))
                freq = x@dat[:,0]
                score = (x@(dat[:,1:3]-dat[:,3:5]))*1000/freq[:,None]
                for j, task in enumerate(TASKS):
                    suffix = f"{label}_tree_{task}"
                    if group=="1975-2025":
                        if label!="all":
                            full[suffix] = score[:,j]
                    else:
                        key = f"{group}_{label}_{task}"
                        periods_by_key[key] = score[:,j]
                        a.test("period_support",flags[str(width),key],populated=np.sum(dat[:,0]>0),
                               blocks=len(dat),zero_draws=np.sum(freq[1:]==0),included=1)
                if group=="1975-2025" and label!="all":
                    full[f"{label}_tree_difference"] = score[:,1]-score[:,0]
        for task in (*TASKS,"difference"):
            suffix = "_tree_"+task
            full["gap_minus_complete"+suffix] = full["any_gap"+suffix]-full["complete"+suffix]
        for data, code, records in [(full,"calendar",table),(periods_by_key,"period",periods)]:
            verify_bands(a,records,{k:v[0] for k,v in data.items()},{k:v[1:] for k,v in data.items()},
                         code,width,"day","blocks_"+code)


def extras(a, data, root, out, support):
    table = rows(out/"masks.csv")
    check(len(by(table,"period event donor"))==240,"Donor checks")
    with checked(root/"diagnostics/diagnostics.npz",
                 "e36a41b4c1a1cdcd0fd24aa181f509d7b63b1cba27c484e8c3392249aeb18aac") as z:
        available = z["hidden"]
        scores = z["D"][:,:,None,-2:]-z["loss"][:,:,:,0,-2:]
    for r in table:
        j = TASKS.index(r["event"])
        yr = years(r["period"])[22:]
        n = int(available[yr,:,0,0].sum())
        key = r["donor"]
        select = [0] if key=="observed" else list(range(1,23)) if key=="average" else [int(key)-1974]
        vals = scores[yr,:,:,j].sum((0,1))*1000/n
        shifted = vals[select]
        a.test("masks",r,n=n,cases_changed=available[yr,:,:,3].sum((0,1))[select].mean(),
               original=vals[0],diff_1000=shifted.mean(),change=shifted.mean()-vals[0],
               flipped=np.sum(np.sign(shifted)*np.sign(vals[0]) < 0),donors=len(shifted),
               low=shifted.min(),high=shifted.max())
    scalar = checked(data/"wind.npy","2bea031ab10ab177524f2881ac7a171616c6a4d542854b9bdbf1b4c19a9e7357")
    vector = checked(data/"vector.npy","83838ac032e7a2fa5e4031560ce597c7ec028444f22cab7aa564975726f8500f")
    names = ["complete","any_gap","gap_some_wind_both","gap_no_wind_one_or_both",
             "gap_vector_both","gap_no_vector_one_or_both","gap_18_vectors_both","gap_lt18_one_or_both",
             "with_18_vectors_both","with_vector_both","with_any_scalar_both","all"]
    breaks = ["0","1-24","25-48","49-72","73-95","96"]
    table = rows(support/"severity.csv")
    check(len(by(table,"period old new sample event"))==432,"Missing severity cell")
    for r in table:
        year = years(r["period"])
        blocks = slice(10) if r["period"]=="2026-prefix" else slice(None)
        total = scalar[year,blocks,...,0].sum()
        if r["sample"] == "new":
            mat = scalar[year,blocks,:,breaks.index(r["new"])].sum(2)
        elif r["sample"] == "joint":
            mat = scalar[year,blocks,breaks.index(r["old"]),breaks.index(r["new"])]
        else:
            mat = vector[year,blocks,names.index(r["sample"])]
        mat = mat.reshape(-1,7)
        j = TASKS.index(r["event"])
        size = int(mat[:,0].sum())
        gap = float(mat[:,3+j].sum())
        supported = np.count_nonzero(mat[:,0])
        if supported>1:
            omitted = (gap-mat[:,3+j])*1000/(size-mat[:,0])
        a.test("severity",r,n=size,populated=supported,total_blocks=len(mat),
               prevalence=mat[:,1+j].sum()/size if size else "",
               mean_old_hours=mat[:,5].sum()/size if size else "",
               mean_new_hours=mat[:,6].sum()/size if size else "",
               sum_D_minus_W=gap, contribution=gap*1000/total,gap=gap*1000/size if size else "",
               delete_low=omitted.min() if supported>1 else "",delete_high=omitted.max() if supported>1 else "")


def run(root, data, out, support):
    reviewer = Reviewer()
    with checked(root/"panel/losses.npz",
                 "9cfa37217bfc465587d7bf791dd11b7934c809d18d2366f7f6f0ad2e6144862a") as x:
        count = x["subset_n"][:,:8]
        labels = x["subset_events"][:,:8]
        risk = x["subset_sq"][:,:8,:3,6:8,2:]
    c = checked(data/"tree.npy","9dfc9f4f57157881a0aa37895b0c1e124350232d5bf6ffc204ab969483b32f1f")
    gap = np.diff(risk,axis=3).squeeze(3)*-1000
    entry(reviewer, count, labels, risk, out)
    samples(reviewer,c,out)
    estimable(reviewer,count,gap,c,out)
    calendar_check(reviewer,count,gap,c,out,support)
    extras(reviewer,data,root,out,support)
    return reviewer.report()


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for arg in ("public","data","scores","severity","out"):
        p.add_argument(arg,type=Path)
    a = p.parse_args()
    report = run(a.public,a.data,a.scores,a.severity)
    with a.out.open("x",encoding="ascii",newline="\n") as f:
        json.dump(report,f,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")
    print(report)
