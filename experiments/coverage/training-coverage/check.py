"""Check dates, masks, fits and scores independently of the policy scoring routines."""
import argparse
from datetime import datetime
from hashlib import sha256
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from fit_support import (PLAN, COUNTS, HERE, HOUR, ROOT, TASKS, digest, read, read_rows, require,
                         save, sources, utc)
from score_support import sealed

HISTORY = {"wind-field-grid":"d1","dst-grid":"d2","psp-to-solo-grid":"solo","solo-to-psp-grid":"psp"}


def number(row,k):
    return np.nan if row[k]=="" else float(row[k])


def indexed(table, columns):
    rows = {tuple(r[k] for k in columns):r for r in table}
    require(len(rows)==len(table), "Nonunique key")
    return rows


def verify_fits(run,cache,out,forecasts):
    enrollment = indexed(read_rows(out/"membership.csv"), ("task","fold"))
    maximum, count = 0., 0
    for task,key,t,x,y,g,base,add,tail,ready in sources(run,cache):
        row = enrollment.pop((task,key))
        raw = lambda a:sha256(np.asarray(a,dtype="<i8").tobytes()).hexdigest()
        with np.load(run/"folds"/task/(key+".npz"),allow_pickle=False) as f:
            old, issue, v = f["tr_time"], f["test_time"], f["test_x"]
        original = np.isin(t,old)
        near = key!="transfer"
        if near:
            eligible = np.isfinite(y) & ~np.isfinite(x).all(axis=1)
            require(np.array_equal(np.isfinite(y)&~eligible,original), "Complete-window baseline")
            require(np.all((t<np.datetime64("2020","ns").astype("i8")) |
                           (t>=np.datetime64("2022","ns").astype("i8"))), "Validation gap")
            cutoff = np.datetime64(str(int(key)-1)+"-12-05","ns").astype("i8")
            require(t[-1]+75*HOUR < cutoff <= issue[0], "Clock violation")
            mask = np.ones(len(v),dtype=bool)
            strict = np.isfinite(v).all(axis=(1,2))
            test = np.concatenate([v[:,::-1,j] for j in range(v.shape[2])],axis=1)
        else:
            eligible = np.isfinite(y)&np.isfinite(x[:,0])&~original
            cutoff = np.datetime64("2023-01-01","ns").astype("i8")
            require(t[-1]+25*HOUR <= cutoff <= issue[0], "Transfer leakage")
            finite = np.isfinite(v[:,:,0])
            mask = finite[:,-1]
            strict = mask & (finite[:,-6:].sum(axis=1)>=4) & (finite.sum(axis=1)>=18)
            test = v[mask,-1,:1]
        late = t>old.max()
        require(np.array_equal(original,base) and np.array_equal(eligible,add),"Fit selection")
        expect = (len(old),int(add.sum()),int((eligible&late).sum()))
        require(expect==COUNTS[task][TASKS[task].index(key)] and
                expect==tuple(int(row[k]) for k in ("registered","added","later")), "Changed count")
        require([row[k] for k in ("first","last","cutoff")]==[utc(t[0]),utc(t[-1]),utc(cutoff)],
                "Membership clock")
        require([int(row[k]) for k in ("candidates","missing_label","ineligible_with_label","groups")]==
                [len(t),np.count_nonzero(~np.isfinite(y)),np.sum(np.isfinite(y)&~(original|eligible)),
                 len(np.unique(g[original|eligible]))],"Membership partition")
        require([row[k+"_sha256"] for k in ("registered","added","bracketed")]==[
            raw(old),raw(t[eligible]),raw(t[(eligible & ~late)|original])], "Training clock hashes")
        rows=[r for r in forecasts if r["task"]==task and r["fold"]==key]
        for r,stamp,a,b in zip(rows,issue,mask,strict,strict=True):
            require((r["issue_utc"],r["target_utc"])==(utc(stamp),utc(stamp+(72 if task=="wind-field-grid" else 24)*HOUR))
                    and (r["serve"],r["strict"])==(str(int(a)),str(int(b))),"Test mask or timestamps")
        previous = None
        for mode,take in (("registered",original),("expanded",original|eligible),
                          ("bracketed",original|(eligible&~late))):
            X, Y = x[take].astype(float), y[take]
            if mode=="bracketed" and not (eligible&late).any():
                pred = previous
            elif task=="dst-grid":
                # Reverse memory order and rebuild the tree from the recorded parameters.
                params = read(ROOT/"benchmark/r2/toolkit/tree_parameters.json")
                pred = HistGradientBoostingRegressor(**params).fit(np.asfortranarray(X),Y).predict(test)
            else:
                if near:
                    m = np.nanmean(X,axis=0)
                    X = np.where(np.isfinite(X),X,m)
                    w = np.repeat(1./len(Y),len(Y))
                    penalty = 1./len(Y)
                else:
                    labels = g[take]
                    w = np.array([1./np.sum(labels==j) for j in labels])
                    w /= w.sum()
                    penalty = .01
                center = w@X
                scale = np.sqrt(w@((X-center)**2))
                scale[scale==0] = 1.
                z = (X-center)/scale
                # An augmented least-squares formulation, independently of the fit code.
                design = np.vstack([np.sqrt(w[:,None])*z,np.eye(z.shape[1])*np.sqrt(penalty)])
                response = np.r_[np.sqrt(w)*(Y-w@Y),np.zeros(z.shape[1])]
                coef = np.linalg.lstsq(design,response,rcond=None)[0]
                pred = w@Y+np.nan_to_num((test-center)/scale,nan=0.)@coef
            previous = pred
            stored = np.array([number(r,mode) for r in rows])
            require(np.array_equal(np.isfinite(stored),mask) and np.isnan(stored[~mask]).all(), "Lost abstention")
            err = np.max(np.abs(stored[mask]-pred))
            require(err<1e-8, "Fit or output drift: "+task+" "+key+" "+mode+" "+str(err))
            maximum = max(maximum,float(err))
            count += len(pred)
        print("Checked",task,key,flush=True)
    require(not enrollment,"Unused fit")
    return count, maximum


def weights(groups, mask, orbit):
    counts = np.unique(groups[mask],return_counts=True)
    result = np.zeros(len(groups))
    if orbit:
        for k,n in zip(*counts):
            result[mask & (groups==k)] = 1./(n*len(counts[0]))
    else:
        result[mask] = 1./mask.sum()
    return result


def bootstrap(target, rows, loss, observed, groups):
    """Rebuild bootstrap samples by counting visits to each issue or orbit."""
    rng = np.random.default_rng(20261212 if target in ("psp","solo") else 314159)
    if target in ("psp","solo"):
        by_orbit = np.stack([loss[observed & (groups==g)].mean(axis=0) for g in np.unique(groups[observed])])
        ids = rng.integers(len(by_orbit),size=(10000,len(by_orbit)))
        return np.sqrt(by_orbit[ids].mean(axis=1))
    n = 4000 if target=="d2" else 2000
    totals = np.zeros((n,loss.shape[1]+1))
    data = np.column_stack([loss,observed])
    for y in sorted(set(groups)):
        subset = np.flatnonzero(groups==y)
        length = len(subset)
        if target=="d1":
            block = np.array([(datetime.fromisoformat(rows[i]["issue_utc"][:-1]).timetuple().tm_yday-1)//27
                              for i in subset])
            unique, idx = np.unique(block,return_inverse=True)
            width = len(unique)
            draws = rng.integers(width,size=(n,width))
            counts = np.zeros((n,width),int)
            np.add.at(counts,(np.arange(n)[:,None],draws),1)
            totals += counts[:,idx]@data[subset]
        else:
            width = 28*8
            pieces = (length+width-1)//width
            starts = rng.integers(length,size=(n,pieces))
            for i in range(0,n,100):
                # Expand the actual calendar offsets. Truncate only the final sampled block.
                inds = ((starts[i:i+100,:,None]+np.arange(width))%length).reshape(100,-1)[:,:length]
                totals[i:i+100] += data[subset[inds]].sum(axis=1)
    return np.sqrt(totals[:,:-1]/totals[:, -1:])

def inputs_for(run,target):
    if target=="d1":
        rows=read_rows(run/"calendar/input-grid/d1/ledger.csv")
        fallback={"persistence":"persistence_nt","field-ridge":"strong_nt"}
    elif target=="d2":
        rows=read_rows(run/"calendar/dst-grid/inputs/grid.csv")
        ridge=indexed(read_rows(run/"dst-ridge/ridge.csv"),("issue_utc","target_utc"))
        for r in rows:
            r["ridge"]=ridge[(r["issue_utc"],r["target_utc"])]["prediction"]
        fallback={"persistence":"latest_dst","dst-ridge":"ridge"}
    else:
        rows=[x for x in read_rows(run/"calendar/input-grid/d3/ledger.csv")
              if x["mission"]==target and int(x["in_domain"])]
        for r in rows:
            r["constant"]="400"
            r["carry"]=r["latest_kms"] or "400"
        fallback={"fixed-400":"constant","last-then-400":"carry"}
    return rows,{k:np.array([float(r[v]) for r in rows]) for k,v in fallback.items()}


def verify_scores(run,out,forecasts):
    names=("task","training","fallback")
    table=indexed(read_rows(out/"comparisons.csv"),names)
    cells=indexed(read_rows(out/"cells.csv"),names+("cell",))
    omit=indexed(read_rows(out/"leaveout.csv"),names+("excluded",))
    n=0
    maximum=0.
    def equal(row,**values):
        nonlocal n,maximum
        for k,v in values.items():
            if v=="":
                require(row[k]=="","Expected blank "+k)
            elif isinstance(v,(int,np.integer)):
                require(str(v)==row[k],"Count "+k)
            else:
                diff=abs(float(row[k])-float(v))
                require(diff<1e-7,k+" fails independent arithmetic: "+str(diff))
                maximum=max(maximum,diff)
            n+=1
    for task,target in HISTORY.items():
        orbit=target in ("solo","psp")
        rows,backups=inputs_for(run,target)
        fc=[r for r in forecasts if r["task"]==task]
        require(all((r["issue_utc"],r["target_utc"])==(s["issue_utc"],s["target_utc"])
                    for r,s in zip(rows,fc,strict=True)), "Alignment")
        y=np.array([number(r,"truth_kms" if orbit else "truth_nt") for r in rows])
        valid=np.isfinite(y)
        groups=np.array([r["orbit"] if orbit else r["issue_utc"][:4] for r in rows])
        base=weights(groups,valid,orbit)
        strict=np.array([r["complete" if target=="d1" else "legacy_member"]=="1" for r in rows])
        both=np.array([r["strict"]=="1" for r in fc])
        available=np.array([r["serve"]=="1" for r in fc])
        require(np.array_equal(strict,both),"Historical rule")
        omitted={k:groups==k for k in np.unique(groups)}
        if target=="d2":
            omitted["May-2024-storm"]=np.array([x["episode_id"]=="2024-05-10T19:00:00Z" for x in rows])
        modes=["registered","expanded"]+([] if orbit else ["bracketed"])
        for backup,p in backups.items():
            cols=[]
            for mode in modes:
                f=np.array([number(r,mode) for r in fc])
                cols.extend([np.where(available,f,p),np.where(both,f,p)])
            services=np.column_stack(cols)
            loss=np.where(valid[:,None],(services-y[:,None])**2,0.)
            draws=bootstrap(target,rows,loss,valid,groups)
            scores=np.sqrt(base@loss)
            for j,mode in enumerate(modes[1:],start=1):
                a,b=2*j,2*j+1
                key=(task,mode,backup)
                def metrics(s):
                    return (s[...,a]-s[...,0],s[...,0]-s[...,1],s[...,a]-s[...,b],
                            s[...,a]-s[...,b]-s[...,0]+s[...,1])
                def bounds(i):
                    if not orbit:
                        return "",""
                    full=weights(groups,np.ones(len(y),bool),True)
                    trials=[]
                    for speed in (125.,1000.):
                        u=np.where(valid,y,speed)
                        trials.append((services[:,i]-u)**2-(services[:,i+1]-u)**2)
                    return full@np.min(trials,axis=0),full@np.max(trials,axis=0)
                oldlo,oldhi=bounds(0)
                newlo,newhi=bounds(a)
                d,old,new,change=metrics(scores)
                intervals=[np.percentile(x,[2.5,97.5]) for x in metrics(draws)]
                equal(table.pop(key),served=available.sum(),strict=both.sum(),verified=valid.sum(),
                      old_a=scores[0],new_a=scores[a],old_b=scores[1],new_b=scores[b],train_delta=d,
                      old_gap=old,new_gap=new,change=change,train_low=intervals[0][0],train_high=intervals[0][1],
                      old_low=intervals[1][0],old_high=intervals[1][1],new_low=intervals[2][0],new_high=intervals[2][1],
                      change_low=intervals[3][0],change_high=intervals[3][1],old_full_mse_low=oldlo,
                      old_full_mse_high=oldhi,new_full_mse_low=newlo,new_full_mse_high=newhi)
                for k,mask in (("both",both),("a-only",available & ~both),("neither",~available)):
                    w=base*mask
                    rms=np.sqrt(w@loss/w.sum()) if w.sum() else [""]*len(cols)
                    equal(cells.pop(key+(k,)),scheduled=mask.sum(),verified=(mask&valid).sum(),weight=w.sum(),
                          old_a=rms[0],new_a=rms[a],mse_contribution=w@(loss[:,a]-loss[:,0]))
                for k,takeout in omitted.items():
                    mask=valid & ~takeout
                    s=np.sqrt(weights(groups,mask,orbit)@loss)
                    d,old,new,c=metrics(s)
                    equal(omit.pop(key+(k,)),verified=mask.sum(),train_delta=d,old_gap=old,new_gap=new,change=c)
    require(not (table or cells or omit),"Unexpected study records")
    return n,maximum


def check(run,cache,out):
    forecasts=sealed(out)
    lock=read(out/"score-seal.json")
    require(lock["design"]==PLAN and lock["forecast_seal"]==digest(out/"forecast-seal.json") and
            lock["score_program"]==digest(HERE/"score_support.py"),"Score source or seal changed")
    names=("comparisons.csv","cells.csv","leaveout.csv")
    require(lock["files"]=={k:digest(out/k) for k in names},"Altered outputs")
    with threadpool_limits(limits=1):
        n,err=verify_fits(run,cache,out,forecasts)
        count,diff=verify_scores(run,out,forecasts)
    report=dict(status="passed",design=PLAN,rows=len(forecasts),folds=9,model_values=n,score_fields=count,
                max_prediction_difference=err,max_field_difference=diff,score_seal=digest(out/"score-seal.json"),
                outputs={n:digest(out/n) for n in ("forecasts.csv","membership.csv",*names)})
    save(out/"checks.json",report)
    print(n,"forecast entries and",count,"score fields checked",err,diff,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,required=True)
    p.add_argument("--cache",type=Path)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    check(args.run,args.cache or args.run/"inputs",args.out)
