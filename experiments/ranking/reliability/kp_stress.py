from pathlib import Path
import sys,hashlib,itertools
from datetime import datetime,timedelta
from collections import defaultdict

from transfer import ar,kp,save,read,compile_scores,objective,scoring,contrast,np
from response import bounds,negative
def codes(m):return ' '.join(map(str,m))
def shape(m,t):
 seg=[]
 for i in sorted(m):
  if i-1 not in m or i in t.cuts:seg.append(1)
  else:seg[-1]+=1
 return sorted(seg)
def rolls(t,index,mask):
 start=min(index).replace(hour=0,minute=0)
 n=(max(index)-start).days+1
 slots=[d for d,j in index.items() if j in mask]
 assert slots and len(slots)==len(mask)
 mset={}
 for off in range(n):
  s=[start+(d-start+timedelta(days=off))%timedelta(days=n) for d in slots]
  if any(d not in index for d in s):continue
  m=tuple(sorted(index[d] for d in s))
  if shape(m,t)==shape(mask,t):mset.setdefault(m,off)
 assert mset[mask]==0 and len(mset)>1
 return mset
def main(out):
 out.mkdir()
 edges=[];scores=[];stats=[];sets=[];budget=[];focus=[]
 ref=read('audit1/states.csv')
 old=read(Path(__file__).resolve().parents[1]/'certify/options/tables/grid/grid.csv')
 for first in [False,True]:
  neg={}
  for t in kp(first=first):
   y=t.period;ev=t.events;names=t.names
   ix,gaps=ar.calendar(t,y[-2:])
   gap=tuple(sorted(ix[x] for x in gaps));r=len(shape(gap,t))
   onset=[datetime.fromisoformat(d) for d,p in zip(ev.names,ev.peak) if p>=21]
   strong=tuple(sorted(j for d,j in ix.items() if any(timedelta(hours=24)<x-d<=timedelta(hours=48) for x in onset)))
   assert (len(gap),r,len(onset))==((27,9,6) if y=='2025' else (5,4,4))
   mode='first' if first else 'any'
   def replay(m):
    z=ev.replay(tuple(m))
    H,S,F=np.array([[z[k][field] for k in names] for field in ['all','strong','false']])
    return dict(H=H,S=S,F=F,U=48*H-F)
   def store(key,family,b,k,lo,hi,solo,masks):
    keep=set(names);ind=set(names);leads=0;strict=0;rev=0
    for i,j in itertools.combinations(range(6),2):
     a,c=names[i],names[j]
     mn,mx=lo[i,j],hi[i,j]
     lower,upper=solo[i,j],-solo[j,i]
     assert lower<=mn<=intact[key][i]-intact[key][j]<=mx<=upper
     if mn>0 or mx<0:
      keep.discard(c if mn>0 else a);strict+=1
     if lower>0 or upper<0:
      ind.discard(c if lower>0 else a);leads+=1
     rev+=int(mn<0<mx)
     edges.append(dict(year=y,credit=mode,key=key,set=family,cap=k,runs=b,a=a,b=c,intact=intact[key][i]-intact[key][j],separate_low=lower,separate_high=upper,low=mn,high=mx,min_ids=codes(masks[i,j]),max_ids=codes(masks[j,i])))
    sets.append(dict(year=y,credit=mode,key=key,set=family,cap=k,runs=b,ind=leads,strict=strict,reverse=rev,ind_names=' '.join(sorted(ind)),shared_names=' '.join(sorted(keep))))
   intact=replay(())
   for typ,m in [('archive',gap),('strong',strong)]:
    pattern=rolls(t,ix,m);cases=[()]+list(pattern)
    z=[replay(l) for l in cases]
    arr={k:np.stack([a[k] for a in z]) for k in z[0]}
    print(y,mode,typ,len(m),shape(m,t),len(pattern),flush=True)
    for l,v in zip(cases,z):
     h,f,_=ar.score(ev,l,True)
     assert np.array_equal(v['S'],h[ev.peak>=21].sum(0))
     for j,name in enumerate(names):
      scores.append(dict(year=y,credit=mode,family=typ,offset=pattern.get(l,-1),model=name,files=len(l),**{k:x[j] for k,x in v.items()},ids=codes(l)))
    for j,name in enumerate(names):
     d=dict(year=y,credit=mode,family=typ,model=name,count=len(m),runs=len(shape(m,t)),other_shifts=len(cases)-2)
     for k,v in arr.items():
      d[k+'0']=v[0,j];d[k]=v[1,j];d[k+'_median']=np.median(v[2:,j]);d[k+'_min']=v[2:,j].min();d[k+'_max']=v[2:,j].max()
     stats.append(d)
    for key in ['H','U']:
     a=arr[key];g=a[:,:,None]-a[:,None,:]
     store(key,typ,len(shape(m,t)),len(m),g.min(0),g.max(0),a.min(0)[:,None]-a.max(0)[None,:],{(i,j):cases[g[:,i,j].argmin()] for i,j in itertools.permutations(range(6),2)})
   caps=[len(gap),t.cap];limits=[2,r,'free']
   if first:
    oldt=next(x for x in kp() if x.period==y)
    neg=scoring(oldt,True)[1]
   else:neg=scoring(t,True)[1]
   for key in ['H','U']:
    p=compile_scores(t,objective(t.units,neg,t,key))
    jobs={}
    for i,n in enumerate(names):
     for j in [None]+[j for j in range(6) if i!=j]:
      prob=p[n] if j is None else contrast(p[n],p[names[j]])
      jobs[i,j]=bounds(prob,caps,limits=limits,cuts=t.cuts)
      if j is None:jobs[None,i]=bounds(negative(prob),caps,limits=limits,cuts=t.cuts)
    for k,b in itertools.product(caps,limits):
     lo=np.zeros((6,6),int);solo=lo.copy();masks={}
     for (i,j),d in jobs.items():
      v,l=d[k,b];l=tuple(sorted(map(int,l)))
      assert len(l)<=k and (b=='free' or len(shape(l,t))<=b)
      a=replay(l)[key]
      assert v==((a[i] if i is not None else 0)-(a[j] if j is not None else 0))
      if i is None or j is None:continue
      lo[i,j]=v;masks[i,j]=l
      solo[i,j]=jobs[i,None][k,b][0]+jobs[None,j][k,b][0]
      assert d[k,2][0]>=d[k,r][0]>=d[k,'free'][0]
     if k==t.cap and b==2:
      records=[x for x in (ref if key=='H' else old) if x.get('period')==y and x['rule']==t.rule and x.get('key',key)==key]
      assert len(records)==15
      for x in records:
       i,j=names.index(x['a']),names.index(x['b'])
       assert lo[i,j]==int(x['low']) and -lo[j,i]==int(x['high'])
     store(key,'budget',b,k,lo,-lo.T,solo,masks)
    print(y,mode,key,'bounds replayed',flush=True)
 for fn,rows in [('pairs',edges),('summary',sets),('actual',stats),('rotations',scores)]:save(out/(fn+'.csv'),rows)
if __name__=='__main__':main(Path(sys.argv[1]))
