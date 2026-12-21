"""Recompute paired tests and descriptive summaries from the shareable statistics."""
from pathlib import Path
import sys,json,csv
import numpy as np
from paired import SPAN,draws,interval,STORM_SEED,fmt
from lock import YEARS,EVENTS,TEST,table
def read(p):
    with p.open(newline='') as f: return list(csv.DictReader(f))
def main(src,out):
    out.mkdir(parents=True)
    raw=read(src/'blocks.csv')
    alarms=read(src/'alerts.csv')
    result=[]; groups=[]; hits=[]
    samples={s:[] for s in SPAN}
    for period,ys in [('1993-96',YEARS[:4]),('2022-25',YEARS[4:])]:
        w={s:np.column_stack([draws(y,14,s,STORM_SEED) for y in ys]) for s in SPAN}
        for event in EVENTS:
            rows=[r for r in raw if int(r['year']) in ys and r['event']==event]
            x=np.array([[float(r[k]) for k in ['n','pos',*'SMLH']] for r in rows]).reshape(56,3,6)
            for g,arr in enumerate([x.sum(1),*x.transpose(1,0,2)]):
                t=arr.sum(0)
                val=t[2:]*1000/t[0]
                groups.append(dict(period=period,event=event,stratum=['all','quiet24','earlier','active'][g],
                   n=int(t[0]),positive=int(t[1]),**dict(zip('SMLH',map(fmt,val))),
                   SM=fmt(val[0]-val[1]),ML=fmt(val[1]-val[2]),LH=fmt(val[2]-val[3])))
                if g: continue
                for j,c in enumerate(['SM','ML']):
                    result.append(dict(period=period,event=event,contrast=c,delta=fmt(val[j]-val[j+1])))
                    for s in SPAN:
                        z=w[s]@arr
                        samples[s].append((z[:,j+2]-z[:,j+3])*1000/z[:,0])
        for m in 'SMLH':
            a=[r for r in alarms if int(r['year']) in ys and r['model']=='O'+m]
            assert len(a)==42
            d={k:sum(int(r[k]) for r in a) for k in ('all','all18','neg','fp')}
            hits.append(dict(period=period,view=m,**d,fp_month=fmt(d['fp']/36)))
    for s in SPAN:
        bands,note=interval(samples[s],'12 pooled contrasts',s)
        print(note)
        for r,(lo,hi) in zip(result,bands):r['lo'+str(s)]=fmt(lo);r['hi'+str(s)]=fmt(hi)
    for name,rows in [('primary',result),('strata',groups),('warnings',hits)]:
        table(out/(name+'.csv'),rows)
if __name__=='__main__': main(*map(Path,sys.argv[1:]))
