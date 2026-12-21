"""Independent Wind and spacecraft block, orbit and polynomial checks."""
from pathlib import Path
from datetime import datetime
import numpy as np, csv, json
import argparse
cli=argparse.ArgumentParser(description=__doc__)
cli.add_argument("--run",type=Path,required=True)
cli.add_argument("--study",type=Path,required=True)
cli.add_argument("--out",type=Path,required=True)
args=cli.parse_args()
combined=args.study
d1=args.run/"input-grid/d1"
d3=d1.parent/"d3"
def rows(p):
    return list(csv.DictReader(p.open(encoding='utf8',newline='')))
def arr(t,k):
    return np.array([float(r[k] or 'nan') for r in t])
def pred(t,f):
    vals={r['issue_utc']:float(r['prediction']) for r in rows(f)}
    return np.array([vals.get(r['issue_utc'],np.nan) for r in t])
def load(p):
    return json.loads(p.read_bytes())
gap=[]
def test(a,b):
    x=np.asarray(a,float)
    y=np.asarray(b,float)
    assert x.shape==y.shape
    m=np.abs(x-y).max()
    assert m<1.e-7,(x,y,m)
    gap.append(m)
rep=load(combined/'comparisons.json')
roots=load(combined/'crossings.json')
for target in ('solo','psp','wind'):
    if target=='wind':
        table=rows(d1/'ledger.csv')
        y=arr(table,'truth_nt')
        variant={'control':(arr(table,'filled_nt'),arr(table,'strict_nt')),'models':(arr(table,'strict_nt'),pred(table,combined/'wind-field24.csv'))}
        fallbacks={'persistence':arr(table,'persistence_nt'),'field-ridge':arr(table,'strong_nt'),'training-mean':arr(table,'mean_nt')}
        rng=np.random.default_rng(314159)
        blocks=[datetime.fromisoformat(row['issue_utc'][:-1]) for row in table]
        ids=[t.year*100+(t.timetuple().tm_yday-1)//27 for t in blocks]
        bag=np.column_stack([rng.choice([k for k in sorted(set(ids)) if k//100==yr],(2000,len(set(k for k in ids if k//100==yr)))) for yr in range(2023,2027)])
        mapping={key:i for i,key in enumerate(sorted(set(ids)))}
        bag=np.array([[mapping[k] for k in xx] for xx in bag])
    else:
        table=[r for r in rows(d3/'ledger.csv') if r['mission']==target and r['in_domain']=='1']
        ids=[r['orbit'] for r in table]
        bag=np.random.default_rng(20261212).integers(len(set(ids)),size=(10000,len(set(ids))))
        y=arr(table,'truth_kms')
        variant={'control':(arr(table,'relaxed_ar_kms'),arr(table,'ar_kms')),'models':(arr(table,'ar_kms'),pred(table,combined/(target+'-median12.csv')))}
        fallbacks={'fixed-400':np.full(len(table),400.),'last-then-400':np.nan_to_num(arr(table,'latest_kms'),nan=400.)}
    gids=np.array(ids)
    valid=np.isfinite(y)
    def stat(u,v):
        mask=np.isfinite(u+v+y)
        metrics=[]
        for g in sorted(set(ids)):
            m=(gids==g) & mask
            x,y1=np.sum((u[m]-y[m])**2),np.sum((v[m]-y[m])**2)
            metrics.append([x,y1,m.sum()] if target=='wind' else [x/m.sum(),y1/m.sum(),1])
        h=np.array(metrics)
        a,b,n=h.sum(axis=0)
        aa,bb,nn=h[bag].sum(axis=1).T
        return [np.sqrt(a/n),np.sqrt(b/n),np.sqrt(a/n)-np.sqrt(b/n)],np.sqrt(aa/nn)-np.sqrt(bb/nn)
    def cal(u,v):
        parts=[]
        for g in sorted(set(ids)):
            m=gids==g
            loss=lambda z: (u[m]-z)**2-(v[m]-z)**2
            w,z=loss(np.where(valid[m],y[m],125.)),loss(np.where(valid[m],y[m],1000.))
            parts.append([min(0,0)+np.minimum(w,z).mean(),np.maximum(w,z).mean()])
        return np.mean(parts,axis=0)
    for arm,(a,b) in variant.items():
        grp=rep[target+"_"+arm]
        scores,draws=stat(a,b)
        test([grp['common'][k] for k in ('a','b','delta')],scores)
        test(grp['common']['ci'],np.quantile(draws,[.025,.975]))
        ref=None
        for k,z in grp['policies'].items():
            x=np.where(np.isfinite(a),a,fallbacks[k])
            v=np.where(np.isfinite(b),b,fallbacks[k])
            scores,draws=stat(x,v)
            test([z['policy'][n] for n in ('a','b','delta')],scores)
            test(z['policy']['ci'],np.quantile(draws,[.025,.975]))
            if ref is None:
                ref=draws
            test(z['paired_change_ci'],np.quantile(draws-ref,[.025,.975]))
            test(z['observed_mse_gap'],scores[0]**2-scores[1]**2)
            if target!="wind":
                test(z['scheduled_mse_bounds'],cal(x,v))
    if target=='wind':
        continue
    a,b=variant['control']
    for line in [x for x in rows(combined/'curve.csv') if x['target']==target]:
        f=float(line['alpha'])
        fb=(1-f)*fallbacks['fixed-400']+f*fallbacks['last-then-400']
        x,v=np.where(np.isfinite(a),a,fb),np.where(np.isfinite(b),b,fb)
        test(cal(x,v),[line['lower'],line['upper']])
        m=np.mean([np.nanmean(((x-y)**2-(v-y)**2)[gids==g]) for g in sorted(set(ids))])
        test(m,float(line['observed_mse']))
    for label,items in roots[target].items():
        for f in items:
            fb=(1-f)*fallbacks['fixed-400']+f*fallbacks['last-then-400']
            x,v=np.where(np.isfinite(a),a,fb),np.where(np.isfinite(b),b,fb)
            if label=='measured':
                m=np.mean([np.nanmean(((x-y)**2-(v-y)**2)[gids==g]) for g in sorted(set(ids))])
            else:
                m=cal(x,v)[0 if label=='lower' else 1]
            test(m,0.)
with args.out.open("x",encoding="utf-8",newline="\n") as dest:
    json.dump(dict(status="passed",comparisons=len(gap),max_abs_error=float(max(gap))),dest,indent=2)
    dest.write("\n")
print(len(gap),max(gap))
