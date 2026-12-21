"""Export additive blocks, checkpoint receipts and weights without hourly observations."""
import sys, json
from pathlib import Path
import numpy as np
import lock
from storm import YEARS, SEEDS, array_id, sha, require, bins,hours
from verify_heads import history,features,conv
from fit import write

def main(cache,original,last,new,out):
    views='SMLH'
    out.mkdir()
    (out/'weights').mkdir()
    book,receipts={},{}
    for year in YEARS:
        raw,_,test=history(cache,year)
        z,state=features(test,'S',np.nanmean(raw,(0,1)),np.nanstd(raw,(0,1)))
        z[:,-1,[5,10]]=1.
        batches={}
        allp=[]
        for v in views:
            predictions=[]
            for seed in SEEDS:
                key=f'{year}_tcn_{v}_{seed}'
                path={'M':new,'L':last}.get(v,original)/(key+'.npz')
                d=json.loads(path.with_suffix('.json').read_bytes())
                require(d['view']==v and d['year']==year and d['seed']==seed and d['steps']==384
                    and d['orders']==batches.setdefault(seed,d['orders']) and sha(path)==d['bundle'],'identity')
                with np.load(path,allow_pickle=False) as data:
                    p=data['p']
                    require(array_id(p)==d['predictions'] and ((p>=0)&(p<=1)).all(),'predictions')
                    predictions.append(p)
                    if v=='M':
                        cpu=conv(data,(z,state),'O')
                        err=float(np.max(np.abs(cpu-p)))
                        require(err<3e-5,'cpu replay')
                        w=out/'weights'/(key+'.npz')
                        write(w,{k:data[k] for k in data if k!='p'})
                        d.update(cpu_error=err,weights=sha(w))
                    receipts[key]=d
            allp.append(np.mean(predictions,axis=0))
        book[year]=np.stack(allp,axis=-1)
        print(year,'checked',flush=True)
    lock.write(out/'receipts.json',receipts)
    lock.SERVICES=['O'+v for v in views]
    parts=[]; alerts=[]; cuts=[]
    for year in YEARS:
        if year in lock.TEST:
            c=lock.calibration(cache,year-1,book[year-1]); cuts.extend(c)
        u,active,y,valid,onset=lock.targets(cache,year)
        if year in lock.TEST:
            q,_=lock.hits(year,book[year],np.array([r['threshold'] for r in c]),u,y,valid,onset)
            alerts.extend(q)
        d=bins(cache,year,hours(year),False)[:,0]
        group=np.where(active,2,(d[u[:,None]+np.arange(-25,-2)]<=-50).any(1).astype(int))
        for j,name in enumerate(lock.EVENTS):
            loss=(book[year][:,j]-y[:,j,None])**2
            for b in range(14):
                for g in range(3):
                    pick=(u//672==b)&valid[:,j]&(group==g)
                    parts.append(dict(year=year,event=name,block=b,state=g,n=int(pick.sum()),pos=int(y[pick,j].sum()),
                        **dict(zip(views,loss[pick].sum(0)))))
    for name,t in [('blocks',parts),('alerts',alerts),('cuts',cuts)]:
        lock.table(out/(name+'.csv'),t)
    print(len(receipts),len(parts),len(alerts),max(d.get('cpu_error',0) for d in receipts.values()))
if __name__=='__main__': main(*map(Path,sys.argv[1:]))
