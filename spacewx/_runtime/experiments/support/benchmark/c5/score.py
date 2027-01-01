"""Post-prediction scoring, full and predeclared sensitivity cohorts. No fitting."""
from pathlib import Path
import numpy as np
import csv,hashlib,json,math,argparse
from collections import defaultdict,Counter
HERE=Path(__file__).resolve().parent
def read(p,lock):
    if hashlib.sha256(p.read_bytes()).hexdigest()!=lock:raise ValueError(str(p))
    with p.open(encoding='utf-8-sig') as f:rows=list(csv.DictReader(f))
    q={(r['mission'],r['issue'],r['target']):r for r in rows}
    if len(q)!=len(rows):raise ValueError('duplicate issue')
    return q

FIELDS=['constant','last','avg24','ar','ridge','local_ridge','forest','hgb','gru','bolt','chronos2','gru0','gru1']
def measure(rows):
    blocks=defaultdict(list)
    for r in rows:
        v=np.array([float(r[k]) for k in FIELDS])
        if not np.isfinite(v).all():raise ValueError('non-finite forecast')
        blocks[r['orbit']].append((v-float(r['truth']))**2)
    m=np.stack([np.mean(v,axis=0) for k,v in sorted(blocks.items())])
    if len(m)<2:raise ValueError('insufficient orbits')
    rmse=np.sqrt(m.mean(0))
    day=np.sqrt(np.mean([v for b in blocks.values() for v in b],0))
    idx=np.random.default_rng(20261212).integers(0,len(m),(10000,len(m)))
    rep=np.sqrt(m[idx].mean(1))
    loo=np.sqrt(np.maximum(0,m.sum(0)-m)/(len(m)-1))
    stats={}
    for j,k in enumerate(FIELDS):
        q=stats[k]=dict(rmse=rmse[j],day_rmse=day[j])
        for ref in ['ar','last']:
            b=FIELDS.index(ref)
            q['vs_'+ref]=dict(delta=rmse[j]-rmse[b],ci95=np.quantile(rep[:,j]-rep[:,b],[.025,.975]).tolist(),
                             orbits_better=int((m[:,j]<m[:,b]).sum()),omit_one_range=np.quantile(loo[:,j]-loo[:,b],[0,1]).tolist())
    return dict(n=len(rows),orbits=len(blocks),days_per_orbit={k:len(v) for k,v in blocks.items()},methods=stats)
def run(panel,folder,subset):
    ref=read(panel/'daily_pairs.csv','b2c815c54784152099f59cd6098b59573845ee7bfee2fb565c8873aa08e1ce64')
    held=read(subset,'47a823cb39039420388a9c7ea51b78daf9256b027368b6951ac600d5feb14f00')
    if not held.keys()<=ref.keys() or len(held)!=241:raise ValueError('mismatched non-overlap set')
    inputs=[]
    for tag in ('small','bolt','chronos2'):
        receipt=json.loads((folder/(tag+'.json')).read_bytes())
        values=read(folder/(tag+'.csv'),receipt['prediction_sha256'])
        if set(values)!=set(ref) or len(values)!=711:raise ValueError('wrong support')
        for name,f in [('protocol','protocol.md'),('code','models.py')]:
            if receipt[name]!=hashlib.sha256((HERE/f).read_bytes()).hexdigest():raise ValueError(f)
        inputs.append(receipt['inputs'])
        for key,z in values.items():
            for c,v in z.items():
                if c in keycols:continue
                if c in ref[key] or c not in FIELDS or not math.isfinite(float(v)):raise ValueError(c)
                ref[key][c]=v
    if inputs[1:]!=inputs[:1]*2:raise ValueError('histories differ')
    stats={}
    for m in ['psp','solo']:
        el={k:r for k,r in ref.items() if k[0]==m}
        ok={k:r for k,r in el.items() if r['truth']}
        dst=stats[m]=dict(eligible=len(el),missing=len(el)-len(ok))
        for name,sub in [('all',list(ok.values())),('no_shared_hour',[v for k,v in ok.items() if k in held]),
                         ('complete_history',[v for v in ok.values() if int(v['hours'])==24])]:
            dst[name]=measure(sub)
            print(m,name,dst[name]['n'],{k:round(v['rmse'],2) for k,v in dst[name]['methods'].items()})
        if (len(el),len(ok))!=((268,224) if m=='psp' else (443,381)):raise ValueError(m)
    with (folder/'per_orbit.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['target_mission','orbit','days']+FIELDS)
        for orbit in sorted({v['orbit'] for v in ref.values()}):
            g=[v for v in ref.values() if v['orbit']==orbit and v['truth']]
            if g:w.writerow([g[0]['mission'],orbit,len(g)]+[math.sqrt(sum((float(v[k])-float(v['truth']))**2 for v in g)/len(g)) for k in FIELDS])
    (folder/'score.json').write_text(json.dumps(stats,indent=2,allow_nan=False)+'\n',encoding='utf8')
keycols=['mission','issue','target']
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--panel',type=Path,required=True)
    p.add_argument('--folder',type=Path,default=HERE/'results')
    p.add_argument('--subset',type=Path,default=HERE/'c5_nonoverlap.csv')
    a=p.parse_args()
    run(a.panel,a.folder,a.subset)
