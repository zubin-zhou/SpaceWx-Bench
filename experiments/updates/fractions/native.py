"""Rebuild the three physical panels without Dst data. Requires locked originals.

New, narrower path. It verifies the exact non-Dst subset of both original ledgers.
The numerical forecast files produced by this program must remain private.
"""
import argparse
import csv
from pathlib import Path
from types import SimpleNamespace
import sys
import numpy as np
from threadpoolctl import threadpool_limits

sys.path.insert(0,str(Path(__file__).resolve().parent))
from issue import need,sha,save,rows
from wind import locked_arrays,fmt
from cohorts import export

FORECAST="2116ebb5a9296f025b3e1fc1d2b30720052d256577afc5c627fa957fbb11111b"
EVALUATION="7ae901366e543f9188e232810ef21bb517f955db414e08c9de833a0ee43e0311"


def original(gen,args,materials):
    receipts=[]
    with gen.kit(args) as bundle:
        wind=list(gen.near_fits(args,bundle,"Wind",receipts))
        ar=list(gen.spacecraft_fits(args,receipts))
    data=gen.pd.concat(wind+ar,ignore_index=True).sort_values(["task","issue_utc","lead"])
    need(len(receipts)==18 and len(data)==6063, "Non-Dst fits")
    gen.table(args.out/"refitted.csv",data)
    path=materials/"companions/updates/forecasts/registered/predictions.csv"
    need(sha(path)=="425027a0315d43f1132b8dd0ae2a66453cccebc961dbc26601e9871b6feb8996",
         "Published numerical forecasts")
    projection=(r for r in rows(path)if r["task"]!="Dst")
    # Compare the independent fit first. Reference scoring uses the original published precision.
    # No validation target is opened in this step. The omitted observation backups must still match exactly.
    worst=0.
    with (args.out/"predictions.csv").open("x",encoding="utf8",newline="")as stream:
        writer=csv.DictWriter(stream,list(data.columns),lineterminator="\n")
        writer.writeheader()
        for fitted,ref in zip(rows(args.out/"refitted.csv"),projection,strict=True):
            for name in ("task","issue_utc","target_utc","lead","group","fold","gaps"):
                need(fitted[name]==ref[name],"Input mismatch")
            for name in ("strict","flex","current","constant"):
                v=ref.get(name)
                if name=="current":
                    v=(ref["ridge_update"] or fitted["base"]) if ref["task"]=="Wind" else fitted["last"]
                need(bool(fitted[name])==bool(v),"Gate mismatch")
                if v:
                    worst=max(worst,abs(float(fitted[name])-float(v)))
                fitted[name]=v
            writer.writerow(fitted)
    need(worst<2e-10,"Numerical refit discrepancy")
    print("Max difference before fixed precision replay",format(worst,".4g"))
    need(sha(args.out/"predictions.csv")==FORECAST,"Non-Dst prediction digest")


def contrasts(gen,arrays,out):
    entries=[]
    lookup={}
    methods={}
    for (fold,h),(x,y,z,times) in arrays.items():
        cols={"mag":np.r_[0:24,72:96],"b":np.r_[0:24],"plasma":np.r_[24:72],"all":np.r_[0:96]}
        q={k:gen.ridge(x[:,j],y,z[:,j])for k,j in cols.items()}
        scale=gen.StandardScaler()
        fit=gen.Ridge(alpha=1.).fit(scale.fit_transform(np.asfortranarray(x)),y)
        methods[fold,h]=scale,fit
        for i,time in enumerate(times):
            p=z[i]
            valid=np.isfinite(p)
            target=gen.utc(gen.replay.clocks([time])[0]+h*gen.HOUR)
            base=p[0]if valid[0]else y.mean()
            entry=dict(issue=time,target=target,lead=h,fold=fold,complete=int(valid.all()),
                mag_ready=int(valid[cols["mag"]].all()),b_ready=int(valid[:24].all()),
                plasma_ready=int(valid[24:72].all()),persistence=fmt(base),
                current=fmt(q["b"][i]if valid[:24].all()else base),mean=fmt(y.mean()))
            entry.update({k:fmt(v[i])for k,v in q.items()})
            entries.append(entry)
            if entry["complete"]:
                lookup[target,h]=(time,p,fold)
    hybrids=[]
    for date,h in sorted(lookup):
        if h!=24 or (date,72)not in lookup:
            continue
        x=lookup[date,72]
        z=lookup[date,24]
        item=dict(target=date,earlier=x[0],issue=z[0],same_fold=int(x[2]==z[2]))
        for i in range(8):
            field=z[1]if i&4 else x[1]
            plasma=z[1]if i&2 else x[1]
            v=np.r_[field[:24],plasma[24:72],field[72:]]
            scale,reg=methods[(z[2],24)if i&1 else (x[2],72)]
            item[f"f{i:03b}"]=fmt(reg.predict(scale.transform(v[None,:]))[0])
        hybrids.append(item)
    for name,seq,sig in (("nested",entries,"7eb04535358f6430a5b13725b4edd06dd0a1f6b40d4ff0ac28e4cce62ebd3525"),
                        ("hybrid",hybrids,"ddc10494c530c3358c68ac6d2066480134be78dd04c9c0d9dd41a235b51fe5ee")):
        file=out/(name+".csv")
        with file.open("x",encoding="utf8",newline="") as io:
            writer=csv.DictWriter(io,list(seq[0]),lineterminator="\n")
            writer.writeheader()
            writer.writerows(seq)
        need(sha(file)==sig,"Wind contrast digest "+name)


def attach(gen,args):
    folder=args.out
    need(sha(folder/"predictions.csv")==FORECAST,"Pre-outcome seal")
    df=gen.pd.read_csv(folder/"predictions.csv",dtype={"group":str},float_precision="round_trip")
    with gen.kit(args) as bundle:
        for loc in ("Wind","psp","solo"):
            mask=df["task"]==loc
            t=gen.replay.clocks(df.loc[mask,"target_utc"])
            if loc=="Wind":
                _,field=gen.pipeline(args,bundle,loc)
                value=field(t)
            else:
                _,hourly=gen.spacecraft.candidates(gen.build,args.cache/"spacecraft",loc)
                value=hourly.reindex(gen.pd.to_datetime(t,utc=True)).to_numpy()
            df.loc[mask,"truth"]=value
    gen.table(folder/"evaluation.csv",df)
    need(sha(folder/"evaluation.csv")==EVALUATION,"Non-Dst verification digest")


def run(main,materials,kit,cache,choices,out):
    need(sha(main/"experiments/revision/generate.py")=="11d8c31e1fea92dc653bb6a00d0437fcb7e9149ead175f89abcf36fa236664bc",
         "Original generator")
    arrays,gen=locked_arrays(main,kit,cache,materials)
    out.mkdir(parents=True)
    args=SimpleNamespace(kit=kit,cache=cache,out=out)
    original(gen,args,materials)
    contrasts(gen,arrays,out)
    record={p.name:sha(p)for p in sorted(out.glob("*.csv"))}
    save(out/"sealed.json",record)
    attach(gen,args)
    for name,digest in record.items():
        need(sha(out/name)==digest,"Forecast drift")
    export(out,materials,choices,out,out/"sums")
    save(out/"reconstruction.json",dict(forecast=FORECAST,verification=EVALUATION,rows=6063,
                                        groups=sha(out/"sums/groups.csv")))


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ("main","materials","kit","cache","choices","out"):
        ap.add_argument(name,type=Path)
    with threadpool_limits(limits=1):
        run(**vars(ap.parse_args()))
