"""C5 day-ahead archive replay. NASA measured VR, time proxies, orbit-clustered scoring."""
import json
from pathlib import Path
from argparse import ArgumentParser
from collections import Counter
import numpy as np
import pandas as pd
from build import HERE, digest, prepare, CUT

def check(x,msg):
    if not x: raise ValueError(msg)

def make(data,mission):
    obs,rep=prepare(data,mission)
    out=[]
    labels={}
    H=pd.Timedelta(hours=1)
    for a in rep['orbits']:
        if a['role']=='crosses_cut': continue
        dates=pd.date_range((a['start']+25*H).ceil('D'),a['end']-25*H,freq='D')
        for i in dates:
            t=i+24*H
            check(i-25*H>=a['start'] and t+H<=a['end'],'orbit boundary')
            check((t+H<=CUT if a['role']=='train' else i-25*H>=CUT),'time leak')
            r=float(obs.at[i-2*H,'r']) if i-2*H in obs.index else np.nan
            hist=obs.vr.reindex(pd.date_range(i-25*H,i-2*H,freq='h'))
            check(len(hist)==24 and hist.index[-1]+2*H==i,'clock')
            role=('latest_missing' if not np.isfinite(r) else 'outside' if not .32<=r<.80 else
                  'sparse_history' if hist.count()<18 or hist.iloc[-6:].count()<4 else 'ready')
            row=dict(mission=mission,orbit=a['id'],split=a['role'],issue=i.isoformat(),target=t.isoformat(),
                   last_bin=(i-2*H).isoformat(),state=role,hours=int(hist.count()),radius=r)
            if role=='ready':
                row.update(last=hist.iloc[-1],avg6=hist.iloc[-6:].mean(),avg24=hist.mean(),std24=hist.std(ddof=0))
            out.append(row)
        # Targets are never required by the issue eligibility code.
        for i in dates:
            t=i+24*H
            labels[(mission,i.isoformat())]=obs.vr.get(t,np.nan)
    z=pd.DataFrame(out)
    check(z.issue.is_unique,'duplicate')
    return z,labels

def estimator(train,cols):
    weights=1/train.groupby('orbit').orbit.transform('size').to_numpy(dtype=float)
    weights/=weights.sum()
    X=train[cols].to_numpy()
    y=train.truth.to_numpy()
    mu=weights@X
    scale=np.sqrt(weights@((X-mu)**2))
    X=(X-mu)/scale
    b=np.linalg.solve(X.T@(X*weights[:,None])+np.eye(len(cols))*.01,X.T@(weights*(y-weights@y)))
    def predict(frame):
        return weights@y+((frame[cols].to_numpy()-mu)/scale)@b
    return predict,dict(variables=cols,mean=mu.tolist(),scale=scale.tolist(),slopes=b.tolist(),intercept=float(weights@y),
                        training_orbits=sorted(train.orbit.unique().tolist()),n=len(train))

def assess(p):
    names=['constant','last','avg24','ar','ridge','local_ridge']
    sq=p[names].sub(p.truth,axis=0).pow(2)
    m=sq.groupby(p.orbit).mean()
    agg=m.mean()**.5
    res={'orbits':len(m),'days':len(p),'first':p.issue.min(),'last':p.issue.max(),'orbit_counts':dict(Counter(p.orbit)),
         'orbit_weighted_rmse':agg.to_dict(),'day_weighted_rmse':(sq.mean()**.5).to_dict()}
    rng=np.random.default_rng(20261212)
    draws=rng.integers(len(m),size=(10000,len(m)))
    sample=np.sqrt(m.to_numpy()[draws].mean(axis=1))
    for base in ['last','avg24','constant','local_ridge','ar']:
        diff=sample[:,names.index('ridge')]-sample[:,names.index(base)]
        res['ridge_minus_'+base]={'delta':float(agg.ridge-agg[base]),'ci95':np.quantile(diff,[.025,.975]).tolist(),
          'orbits_better':int((m.ridge<m[base]).sum())}
    return res

def run(data,out):
    out.mkdir(exist_ok=True,parents=True)
    check(__debug__,'disable optimization')
    review=json.loads((out/'receipts.json').read_bytes())
    for role,x in review['files'].items():
        check(digest(data/x['file'])==x['sha256'],'input must match panel receipt')
    z1,l1=make(data,'psp')
    z2,l2=make(data,'solo')
    label={**l1,**l2}
    panel=pd.concat([z1,z2],ignore_index=True)
    allpred=[]
    def apply_labels(p):
        return p.assign(truth=[label[(m,i)] for m,i in zip(p.mission,p.issue)])
    fits={}
    models={}
    predictors=['last','avg6','avg24','std24']
    index=panel[['mission','orbit','split','issue','target','last_bin','state','hours']].copy()
    for m in ('solo','psp'):
        a=apply_labels(panel[(panel.mission==m)&(panel.split=='train')&(panel.state=='ready')]).dropna(subset=['truth'])
        for name,col in [('ridge',predictors),('ar',['last'])]:
            models[m,name],fits[m+'_'+name]=estimator(a,col)
    for src,dst in [('psp','solo'),('solo','psp')]:
        q=panel[(panel.mission==dst)&(panel.split=='test')&(panel.state=='ready')].copy()
        check(not set(q.orbit)&set(fits[src+'_ridge']['training_orbits']),'orbit leak')
        q['source']=src
        q['constant']=400.
        for name in ('ar','ridge'):
            q[name]=models[src,name](q[predictors])
        q['local_ridge']=models[dst,'ridge'](q[predictors])
        allpred.append(q)
    p=pd.concat(allpred,ignore_index=True)
    check(np.isfinite(p[['ar','ridge','local_ridge','avg24','last']].to_numpy()).all(),'missing forecast')
    p=apply_labels(p)
    allobs=apply_labels(index)
    index['has_target']=allobs.truth.notna().astype(int)
    result={'units':'km/s','hashes':{f:digest(HERE/f) for f in ('forecast.py','forecast_protocol.md','build.py')},'fit':fits,
            'coverage':{},'transfers':{}}
    for (m,s),z in index.groupby(['mission','split']):
        ready=z[z.state=='ready']
        result['coverage'][m+'_'+s]=dict(candidates=len(z),stages=dict(Counter(z.state)),
               missing_target_when_ready=int((ready.has_target==0).sum()),scored=int(ready.has_target.sum()))
    for (src,dst),a in p.dropna(subset=['truth']).groupby(['source','mission']):
        result['transfers'][src+'_to_'+dst]=assess(a)
        print(src,dst,len(a),result['transfers'][src+'_to_'+dst]['orbit_weighted_rmse'])
    index.to_csv(out/'daily_roster.csv',index=False,lineterminator='\n')
    p.to_csv(out/'daily_pairs.csv',index=False,float_format='%.10f',lineterminator='\n')
    (out/'daily_summary.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf8')
if __name__=='__main__':
    parser=ArgumentParser()
    parser.add_argument('--data',type=Path,default=HERE/'data')
    parser.add_argument('--out',type=Path,default=HERE/'results')
    args=parser.parse_args()
    run(args.data,args.out)
