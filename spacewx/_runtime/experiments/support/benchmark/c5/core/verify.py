"""Verify locked cells and orbit-wise losses. Supplemental per-bin support check."""
import csv,json,statistics as st,math,hashlib,argparse
from pathlib import Path
from collections import defaultdict
from datetime import datetime,timezone
HERE=Path(__file__).resolve().parent
def require(condition):
    if not condition: raise ValueError("C5 verification failed")
def read(q):
    with q.open(encoding='utf8') as f:return list(csv.DictReader(f))
def verify(d):
    def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
    for name,expected in [('panel.csv','5a275c5fa4273df9e8fe560b6c000b420616ab5a57c1ae3de43ce5052593db4a'),
                          ('orbits.csv','66dae4853ffb9a63259d0f3fded5734b67f1464e8c81ee3cc72b8d279384d1a9')]:
        require(sha(d/name)==expected)
    cutoff=datetime(2023,1,1,tzinfo=timezone.utc)
    tracks=read(d/'orbits.csv')
    for t in tracks:
        start,end=[datetime.fromisoformat(t[f]) for f in ('start','end')]
        require(t['role']==('train' if end<=cutoff else 'test' if start>=cutoff else 'crosses_cut'))
    cells=read(d/'panel.csv')
    rows=read(d/'pairs.csv')
    report=json.loads((d/'summary.json').read_bytes())
    require(sha(HERE/'score.py')==report['score_sha256'])
    def key(x):return x['orbit'],x['phase'],x['bin']
    test={key(t):t for t in cells if t['partition']=='test'}
    require(len(test)==len(rows)==len({key(t) for t in rows})==219)
    require(all(all(t[k]==v for k,v in test[key(t)].items()) for t in rows))
    scores={}
    for src,dst in [('psp','solo'),('solo','psp')]:
        old=[t for t in cells if t['partition']=='train' and 6<=int(t['bin'])<=9]
        z=[t for t in old if t['mission']==src]
        def limits(b,m):
            u=[float(t['r']) for t in old if t['bin']==b and t['mission']==m]
            return min(u),max(u)
        bounds={}
        for b in ['6','7','8','9']:
            a,h=limits(b,src)
            c,k=limits(b,dst)
            bounds[b]=(max(a,c),min(h,k))
        def strict(t):
            lo,hi=bounds[t['bin']]
            return lo<=float(t['r'])<=hi
        active=[t for t in rows if t['source']==src and t['scope']=='common']
        def weight(t):return 1/sum(a['orbit']==t['orbit'] for a in z)
        for t in active:
            require(t['mission']==dst and t['partition']=='test')
            for col in ['mean','by_bin']:
                sub=[a for a in z if col=='mean' or t['bin']==a['bin']]
                pred=sum(weight(a)*float(a['q50']) for a in sub)/sum(map(weight,sub))
                require(abs(pred-float(t[col]))<1e-7)
        def measure(arr):
            orbits={t['orbit'] for t in arr}
            res={}
            for method in ['const400','mean','by_bin','curve','ridge','same_star_bin']:
                by_orbit=defaultdict(list)
                for t in arr:
                    by_orbit[t['orbit']].append((float(t[method])-float(t['q50']))**2)
                res[method]=math.sqrt(st.mean(st.mean(a) for a in by_orbit.values()))
            return dict(n=len(arr),orbits=len(orbits),rmse=res)
        tag=src+'_to_'+dst
        primary=measure(active)
        for k,v in primary['rmse'].items():
            require(abs(v-report['transfers'][tag]['common']['rmse'][k])<1e-7)
        scores[tag]=dict(primary=primary,posthoc_within_each_bin=measure(list(filter(strict,active))))
    return {'verified':True,'matches_locked_panel':True,'per_bin_range_au':bounds,'scores':scores}
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=HERE/'results')
    out=p.parse_args().out
    result=verify(out)
    print(json.dumps(result,indent=2))
    (out/'verification.json').write_text(json.dumps(result,indent=2),encoding='utf8')
