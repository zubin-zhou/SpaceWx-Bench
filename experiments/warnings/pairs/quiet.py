"""Optional Dst aggregation. Requires the previously verified local refits."""
from pathlib import Path
import sys, json, csv
import numpy as np

MODELS='MLHP'
PAIRS=['ML','LH','PL','PH']
PERIODS={'1994-96':(1994,1995,1996),'2023-25':(2023,2024,2025)}
def table(f,rows):
    with f.open('x',newline='',encoding='utf8')as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader();w.writerows(rows)
def aggregate(cache,M,L,H,receipts,dest):
    from storm import YEARS, SEEDS, fold, rate, bins, hours, array_id, sha
    from lock import targets
    dest.mkdir()
    pinned=json.loads(receipts.read_bytes())
    blocks=[]; cuts=[]; pairs=[]; prior={}
    for year in YEARS:
        x,y,z=fold(cache,year)
        values={}
        for view,folder in zip('MLH',[M,L,H]):
            ps=[]
            for seed in SEEDS:
                key=f'{year}_tcn_{view}_{seed}'
                path=folder/(key+'.npz')
                assert sha(path)==pinned[key]['bundle']
                with np.load(path,allow_pickle=False)as f:
                    a=f['p']
                    assert array_id(a)==pinned[key]['predictions']
                    ps.append(a)
            values[view]=np.mean(ps,axis=0)[:,2]
        values['P']=rate(x,y[:,2:],z)[:,2]
        pred=np.column_stack(list(values.values()))
        assert np.isfinite(pred).all()and ((pred>=0)&(pred<=1)).all()
        u,active,t,v,onset=targets(cache,year)
        d=bins(cache,year,hours(year),False)[:,0]
        assert np.array_equal(z[:,-24:,0],d[u[:,None]+np.arange(-25,-1)])
        quiet=(z[:,-24:,0]>-50).all(1)
        truth=t[:,2]
        for pop,ok in [('all',v[:,2]),('quiet24',v[:,2]&quiet)]:
            if year in sum(PERIODS.values(),()):
                prev,cut,nneg,hit=prior[pop]
                assert prev==year-1
                alarm=(pred>cut)&ok[:,None]
                neg=ok&~truth
                eligible=ok&truth
                evt=np.unique(onset[eligible])
                lead=np.zeros((len(evt),4),int)
                maxlead=np.zeros(len(evt),int)
                for j,h in enumerate(evt):
                    m=eligible&(onset==h)
                    maxlead[j]=int(h-min(u[m]))
                    lead[j]=np.max(alarm[m]*(h-u[m,None]),axis=0)
                    # Direct scan using the event-relative issue window.
                    possible=np.flatnonzero(ok&(u>h-30)&(u<=h-6))
                    assert np.array_equal(possible,np.flatnonzero(m))
                    for i in range(4):
                        ix=possible[alarm[possible,i]]
                        assert lead[j,i]==(h-u[ix[0]]if len(ix)else 0)
                for i,name in enumerate(MODELS):
                    cuts.append(dict(year=year,pop=pop,model=name,calibration=prev,neg=nneg,fp=int(hit[i]),cut=float(cut[i])))
                for block in range(14):
                    take=u//672==block
                    ix=evt//672==block
                    for i,name in enumerate(MODELS):
                        a=lead[ix,i]
                        blocks.append(dict(year=year,pop=pop,block=block,model=name,origins=int((ok&take).sum()),neg=int((neg&take).sum()),fp=int((neg&take&alarm[:,i]).sum()),events=int(ix.sum()),possible18=int((maxlead[ix]>=18).sum()),hits=int((a>=6).sum()),hits18=int((a>=18).sum()),hours=int(a.sum()),**{f'h{k}':int((a==k).sum())for k in range(6,30)}))
                    for pair in PAIRS:
                        left,right=[lead[ix,MODELS.index(t)]for t in pair]
                        pairs.append(dict(year=year,pop=pop,block=block,pair=pair,events=int(ix.sum()),added=int(((left<18)&(right>=18)).sum()),lost=int(((left>=18)&(right<18)).sum()),both=int(((left>=18)&(right>=18)).sum())))
            negcal=ok&~truth&(u+31<hours(year)-648)
            n=int(negcal.sum())
            cut=np.sort(pred[negcal],axis=0)[::-1][n//20]
            fp=(pred[negcal]>cut).sum(0)
            assert (fp<=n//20).all()
            prior[pop]=year,cut,n,fp
        print(year,'checked',flush=True)
    for name,v in [('blocks',blocks),('cuts',cuts),('paired',pairs)]:table(dest/(name+'.csv'),v)
if __name__=='__main__':
    assert len(sys.argv)==7
    aggregate(*map(Path,sys.argv[1:]))
