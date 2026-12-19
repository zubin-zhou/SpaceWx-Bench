"""One D7 predictor, the corresponding R1 alternatives, and an exact hit comparison."""
import argparse, csv, hashlib, importlib.util, json, os, subprocess, sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import shutil
for key in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS"):
    os.environ[key]="1"
import numpy as np
here=Path(__file__).resolve().parent
root=here.parents[1]
sys.path[:0]=[str(here),str(root),str(root/"experiments/controls")]
from controlled import Controlled
from spacewx import core
from spacewx.selection import ridge
from wx_metrics import cuts, join_leads, detect, save, read_csv, require
import bench
tool=root/"experiments/certify/run.py"

def run(*args):
    subprocess.run([sys.executable,"-B",*args],check=True,cwd=root)

def candidates(columns):
    def factory(alpha):
        def fit(train):
            x=train.x[:,columns]
            est=ridge(SimpleNamespace(x=x,mask=np.isfinite(x),weight=train.weight,y=train.y),alpha,True)
            return lambda batch:est(SimpleNamespace(x=batch.x[:,columns]))
        return fit
    return {f"ridge_{a}":factory(a) for a in (.001,.1,1.)}

def blind(batch):
    return replace(batch,y=None,weight=None)

def predict(fn,batch):
    v=np.asarray(fn(blind(batch)),float)
    require(v.shape==(len(batch),) and np.all((v>=0)&(v<=1)),"Return one finite probability in [0,1] per row.")
    return v

def select(split,grid):
    require(isinstance(grid,dict) and grid,"candidates('D7') must return a non-empty dictionary.")
    pick=None
    for name,fit in grid.items():
        fn=fit(split.train)
        pred=predict(fn,split.val)
        loss=float(np.mean((pred-split.val.y)**2))
        if pick is None or loss<pick[0]:
            pick=(loss,str(name),fn,pred)
    return pick

def options(rows):
    # Convert physical Kp to integer thirds, the D7 input convention.
    x=np.array([[float(r["native"]),round(3*float(r["bulletin_kp"])),int(r["lead_h"])] for r in rows])
    from spacewx.development import Partition
    return Partition(x,None,None,np.array([r["issue_utc"] for r in rows]),np.array([r["target_utc"] for r in rows]),
                     x[:,2].astype(int).astype(str),("native","kp_thirds","lead"))

def save_options(f,rows,values):
    with f.open("x",encoding="utf8",newline="") as h:
        writer=csv.writer(h)
        writer.writerow(["id","p"])
        writer.writerows((r["id"],p) for r,p in zip(rows,values,strict=True))

def emit(folder,split,grid,rows,batch):
    loss,name,fn,valid=select(split,grid)
    test=predict(fn,split.test)
    with (folder/"valid.csv").open("x",encoding="utf8",newline="") as f:
        w=csv.writer(f)
        w.writerow(["group","issue_utc","target_utc","prediction"])
        w.writerows(zip(split.val.group,split.val.issue,split.val.target,valid,strict=True))
    with (folder/"calls.csv").open("x",encoding="utf8",newline="") as f:
        w=csv.writer(f)
        w.writerow(bench.FIELDS)
        for (panel,k),p in zip(bench.schedule(core.load_dataset("KP"),core),test,strict=True):
            w.writerow(bench.row(panel,k)+[p])
    save_options(folder/"options.csv",rows,predict(fn,batch))
    return {"selected":name,"validation_brier":loss}

def bank():
    for panel in ["fixed-valid24","fixed-year25","fixed-year26"]:
        with np.load(root/"experiments/choice/bank"/(panel+".npz")) as d:
            yield panel,dict(d)

def option_index(rows):
    # Regenerate the option ID from its file. Never use CSV row order as a rank.
    indexed={r["id"]:r for r in rows}
    order=[]
    for panel,d in bank():
        for i,j in zip(*np.nonzero(d["ids"]>=0)):
            file=d["files"][d["ids"][i,j]]
            key="|".join([panel,d["issue"][i],str(int(d["lead"][i])),file])
            token=hashlib.sha256(key.encode()).hexdigest()[:24]
            r=indexed.pop(token)
            require(r["issue_utc"]==d["issue"][i] and r["target_utc"]==d["target"][i],"Option calendar changed.")
            order.append(dict(id=token,split=r["split"],issue_utc=r["issue_utc"],target_utc=r["target_utc"],
                              rank=int(j),file=file))
    require(not indexed and len(order)==len(rows)==29868,"Option coverage changed.")
    return order

def read_options(f,order):
    needed={r["id"] for r in order}
    data={}
    with f.open(encoding="utf-8-sig",newline="") as stream:
        rd=csv.reader(stream,strict=True)
        require(next(rd,None)==["id","p"],"Use the id,p header for options.csv.")
        for row in rd:
            require(len(row)==2,"Expected exactly two columns in options.csv.")
            token,text=row
            require(token not in data,f"Duplicate option ID {token}.")
            require(token in needed,f"Unknown option ID {token}.")
            p=float(text)
            require(0<=p<=1,f"Invalid probability for {token}.")
            data[token]=p
    missing=sorted(needed-set(data))
    if missing:
        raise ValueError(f"Missing {len(missing)} options, including {missing[0]}. Look up IDs in option_index.csv.")
    return data

def alignment(folder,split,rows,order):
    c=read_options(folder/"options.csv",order)
    canonical={(r["issue_utc"],r["target_utc"]):c[r["id"]] for r in order if r["rank"]==0}
    features={r["id"]:r for r in rows}
    maps={}
    for tag,part in [("valid",split.val),("calls",split.test)]:
        given=read_csv(folder/(tag+".csv"))
        d={(r["issue_utc"],r["target_utc"]):float(r["prediction"]) for r in given}
        require(len(d)==len(given)==len(part),f"Missing or repeated rows in {tag}.csv.")
        for u,t,x in zip(part.issue,part.target,part.x,strict=True):
            require((u,t) in d,f"Missing {tag} call {u} to {t}.")
            maps[u,t]=(d[u,t],x)
    for r in order:
        k=r["issue_utc"],r["target_utc"]
        p,x=maps[k]
        s=features[r["id"]]
        require(abs(float(s["native"])-x[0])<=1e-10 and float(s["lead_h"])==x[2],"Input mismatch.")
        if r["rank"]==0:
            require(abs(3*float(s["bulletin_kp"])-x[1])<=1e-10,"Primary bulletin changed.")
            require(abs(p-c[r["id"]])<=1e-7,
                    f"D7 and first eligible option disagree for {r['id']}. Apply the same fitted model to both.")
    matched=[];flat={}
    for panel,d in bank():
        mode="valid" if panel=="fixed-valid24" else "test"
        require(d["models"][-1]=="fallback","Base option changed.")
        for i,k in enumerate(zip(d["issue"],d["target"])):
            p,x=maps[k]
            missing=d["ids"][i,0]<0
            require(missing==(k not in canonical)==bool(not np.isfinite(x[1])),"Absent bulletin mismatch.")
            value=float(d["p"][i,-1,-1]) if missing else canonical[k]
            flat[k]=(p,value)
            matched.append(dict(split=mode,issue_utc=k[0],target_utc=k[1],source="Base" if missing else "bulletin",
                                ordinary=p,replay=value))
    require(len(flat)==len(matched)==14960,"Paired calendar changed.")
    save(folder/"alignment.csv",matched)
    return flat

def stages(folder,split,flat,meta):
    # Distinguish imputation, switching to the shared terminal option, and recalibration.
    # The control must have the same event-level notice under both APIs.
    opt=read_options(folder/"fusion.csv",read_csv(folder/"option_index.csv"))
    control={(r["issue_utc"],r["target_utc"]):opt[r["id"]] for r in
             read_csv(folder/"option_index.csv") if r["rank"]=="0"}
    for key,(ordinary,base) in list(flat.items()):
        flat[key]=(ordinary,base,control.get(key,base))
    def paired(d):
        t,ix,_=join_leads(d.issue,d.target,d.x[:,2],d.x)
        z=np.array([flat.get(k,(np.nan,np.nan,np.nan)) for k in zip(d.issue,d.target)])[ix]
        require(np.isfinite(z).all(),"A required paired target is missing.")
        return t,ix,z
    _,vi,V=paired(split.val)
    tt,_,T=paired(split.test)
    val=split.val.y[vi[0]]
    q0,r0=cuts(val,V[:,:,0])
    q1,r1=cuts(val,V[:,:,1])
    q2,_=cuts(val,V[:,:,2])
    archive={r["onset"]:r for r in read_csv(folder/"report/events.csv")
             if r["match"]=="any" and r["quiet_h"]=="3"}
    truth={r["target_utc"]:int(r["gfz"]) for r in core.read("KP","verify")}
    y=np.array([truth[k] for k in tt])
    reference=read_csv(folder/"report/annual.csv")
    results=[];bounds=[];changes=[]
    for yr,w in meta["periods"].items():
        j=w["threshold_order"].index("entry")
        require(np.allclose(q1,np.array(w["thresholds"])[:,j],atol=1e-12,rtol=0),"Validation thresholds disagree.")
        refpos=w["threshold_order"].index("other")
        require(np.allclose(q2,np.array(w["thresholds"])[:,refpos],atol=1e-12,rtol=0),"Fusion thresholds disagree.")
        sel=tt.astype("U4")==yr
        baseline=detect(tt[sel],y[sel],T[:,sel,2]>q2[:,None])
        for ix in baseline.onset:
            require(int(archive[tt[sel][ix]]["Combined"])==int(baseline.hours[ix]),"Fusion event notice changed.")
        for stage,k,q in [("D7",0,q0),("Base only",1,q0),("R1",1,q1)]:
            alarms=T[:,sel,k]>q[:,None]
            e=detect(tt[sel],y[sel],alarms)
            hits=int(e.hit.sum());false=int(e.false.sum())
            neg=(V[:,:,k]>q[:,None]).any(0)&(val==0)
            results.append(dict(year=yr,stage=stage,q24=q[0],q48=q[1],validation_false=int(neg.sum()),
                                allowance=r0["cap"],hits=hits,false_hours=false,u48=48*hits-false))
            if stage=="D7":
                direct=e
                ref=next(r for r in reference if r["year"]==yr and r["service"]=="Entry")
                require((hits,false)==(int(ref["hits"]),int(ref["false_hours"])),"D7 scores disagree.")
            if stage=="R1":
                ref=w["low"]["models"]["entry"]
                require((hits,false)==(ref["full"],ref["full_false"]),"R1 replay disagrees.")
                for ix in e.onset:
                    require(int(archive[tt[sel][ix]]["entry"])==int(direct.hours[ix]),"D7 event notice changed.")
                    changes.append(dict(year=yr,onset=tt[sel][ix],d7_notice=int(direct.hours[ix]),
                                        r1_notice=int(e.hours[ix]),fusion_notice=int(baseline.hours[ix])))
        ref=next(r for r in reference if r["year"]==yr and r["service"]=="Fusion")
        for side in ("low","high"):
            rec=w[side]
            a,b=rec["models"]["entry"],rec["models"]["other"]
            require((int(ref["hits"]),int(ref["false_hours"]))==(b["full"],b["full_false"]),"Fusion anchor changed.")
            endpoint="min" if (side=="low")==(w["a"]=="entry") else "max"
            bounds.append(dict(year=yr,side=endpoint,intact=int(a["full"]-b["full"]),
                gap=int(a["score"]-b["score"]),entry_hits=int(a["score"]),fusion_hits=int(b["score"]),
                entry_false_h=a["false"],fusion_false_h=b["false"],file_count=len(rec["missing"]),
                files=" ".join(rec["missing"]),witness_key=side))
    bounds.sort(key=lambda r:(r["year"],r["side"]=="max"))
    require(len(changes)==104,"Unexpected event count.")
    save(folder/"stages.csv",results)
    save(folder/"endpoints.csv",bounds)
    save(folder/"notice.csv",changes)
    return results,bounds

def bridge(folder,model=None,source=None,templates=False):
    folder=folder.resolve()
    require(not folder.exists(),"Choose a fresh --out directory.")
    folder.mkdir(parents=True)
    data=folder/"data"
    run(tool,"prepare","R1","--out",data)
    rows=read_csv(data/"queries.csv")
    order=option_index(rows)
    save(folder/"option_index.csv",order)
    if templates:
        for cmd,name in [("template","calls.csv"),("validation-template","valid.csv")]:
            run(here/"bench.py",cmd,"D7","--out",folder/name)
        save_options(folder/"options.csv",rows,[""]*len(rows))
        print("Fill calls.csv, valid.csv and options.csv. Use data/queries.csv and option_index.csv for alternatives.")
        print("Then use --replay --from-csv",folder,"--out NEW")
        return
    batch=options(rows)
    split=Controlled("KP").split
    if source:
        for name in ["valid.csv","calls.csv","options.csv"]:
            require((source/name).is_file(),f"Supply {name} in --from-csv. A single D7 CSV cannot reconstruct backups.")
            shutil.copyfile(source/name,folder/name)
        config={"selected":"submitted CSVs"}
    else:
        if model:
            require(model.is_file(),"Supply a trusted adapter with candidates('D7').")
            spec=importlib.util.spec_from_file_location("own_adapter",model.resolve())
            module=importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            grid=module.candidates("D7")
        else:
            grid=candidates([1,2])
        config=emit(folder,split,grid,rows,batch)
        if model:config["adapter_sha256"]=bench.digest(model)
    flat=alignment(folder,split,rows,order)
    _,_,fusion,_=select(Controlled("KP").split,candidates([0,1,2]))
    save_options(folder/"fusion.csv",rows,predict(fusion,batch))
    run(here/"bench.py","score","D7","--csv",folder/"calls.csv","--validation",folder/"valid.csv",
        "--out",folder/"report","--note","D7 predictions include missing outlooks. R1 uses the shared Base on empty lists.")
    replay=folder/"outage"
    run(tool,"compare","R1","--data",data,"--predictions",folder/"options.csv","--against",folder/"fusion.csv","--out",replay)
    run(tool,"replay","R1","--report",replay,"--out",folder/"verified")
    meta=json.loads((replay/"witnesses.json").read_bytes())
    require(meta["protocol"]=="joint-5","Expected a joint allowance.")
    st,end=stages(folder,split,flat,meta)
    config.update(protocol=meta["protocol"],hashes={f:bench.digest(folder/f) for f in [
        "calls.csv","valid.csv","options.csv","fusion.csv","outage/witnesses.json","report/evaluation.json",
        "endpoints.csv","notice.csv","alignment.csv","stages.csv","option_index.csv"]})
    config.update(python=sys.version.split()[0],numpy=np.__version__,runner_sha256=bench.digest(Path(__file__)))
    (folder/"run.json").write_text(json.dumps(config,indent=2)+"\n",encoding="utf8")
    text=["# From one D7 forecast to shared outages","",
          "The [forecast report](report/evaluation.md) scores 4,840 targets at 24 hours. "
          "Both leads cover 4,824 targets and 104 storms. All thresholds use the 2024 validation period.","",
          "## What changed before any files were lost?","",
          "| Window | Policy | Validation negatives alerted | Hits | False hours | U48 (h) |","|---|---|---:|---:|---:|---:|"]
    text += ["| {year} | {stage} | {validation_false} / {allowance} | {hits} | {false_hours} | {u48} |".format(**r) for r in st]
    text += ["","D7 keeps your missing-input predictions. Base only replaces them with the common fallback at the D7 cutoffs. "
             "This intermediate check may exceed the cap. R1 recalibrates with Base on the validation data. "
             "The allowance counts distinct negative intervals alerted at either lead. See [cutoffs](stages.csv), "
             "[104 events](notice.csv) and [per-call alignment](alignment.csv).","",
             "## Can missing files reverse the result?","",
             "All gaps here are **entry minus Fusion**, measured in timely hits. Both services lose the same files, "
             "up to 5% in at most two runs. Each endpoint is attainable on this historical calendar.","",
             "| Window | Intact | Min | Max | Result |","|---|---:|---:|---:|---|"]
    for low,high in zip(end[::2],end[1::2],strict=True):
        a,b=low["gap"],high["gap"]
        label=("Entry always leads" if a>0 else "Fusion always leads" if b<0 else
               "Either can lead" if a<0<b else "Always tied" if a==b==0 else "A tie is possible")
        text.append(f'| {low["year"]} | {low["intact"]:+d} | {a:+d} | {b:+d} | {label} |')
    text += ["","Both extrema passed replay. [File lists and false hours](endpoints.csv) · "
             "[Changed events](outage/witnesses.json) · [Version and hashes](run.json). "
             "In the raw witness file, entry is your model and other is Fusion. Its raw A/B ordering can change by window. "
             "Use witness_key from endpoints.csv. The extreme hit gaps do not bound utility.","",
             "The [option index](option_index.csv) maps each ID to a file. Rank zero is the primary bulletin. "
             "There are 16 unpaired test calls and 630 paired test calls with no bulletin. "
             "These predictions and reports stay on your machine."]
    (folder/"overview.md").write_text("\n".join(text)+"\n",encoding="utf8")
    from forecast_view import view
    view(folder,st,end)
    print("Open",folder/"overview.html")

