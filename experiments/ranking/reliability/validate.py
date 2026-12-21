from evaluate import *
from datetime import datetime
from collections import defaultdict
import csv
preds=panels()
# Check one full roundtrip through the released CSV entry point for every ensemble.
import tempfile
with tempfile.TemporaryDirectory(dir='.') as tmp:
 for j,kind in enumerate(names,6):
  v=np.mean([raw(s,kind,False) for s in seeds],axis=0)
  path=Path(tmp)/(kind+'.csv')
  save(path,[dict(id=r['id'],p=p) for r,p in zip(q,v,strict=True)])
  out,_=entrant.issue(path)
  for a,b in zip(preds,out,strict=True):assert np.array_equal(a.p[:,:,j],b.p[:,:,-1])
for d in preds:
 assert np.all(d.y>=0)
 assert np.array_equal(d.target[:d.t],d.target[d.t:])
 for i in range(0,d.t,8):
  assert len(set(s[:10] for s in d.target[i:i+8]))==1
 assert np.all(d.p[d.length==0,0,:]==d.p[d.length==0,-1,5,None])
 print(d.name,len(d.y),sum(d.length==0),int(d.y.sum()/2))
assert all(int(r['alert_changes'])==0 for r in read('model1/precision.csv'))
P=read('model1/pairs.csv'); assert len(P)==880
ref=read(cert/'options/tables/grid/grid.csv')
look={(r['period'],r['rule'],r['key'],frozenset([r['a'],r['b']])):r for r in ref}
count=0
for r in P:
 k=(r['period'],r['rule'],r['key'],frozenset([r['a'],r['b']]))
 if k in look:
  other=look[k]
  s=1 if r['a']==other['a'] else -1
  assert [int(r['low']),int(r['high'])]==sorted(s*int(other[k]) for k in ['low','high'])
  count+=1
assert count==120
print('original U comparisons',count)
C={(r['rule'],r['key'],r['policy'],r['path'],int(r['offset'])):int(r['loss']) for r in read('audit1/cases.csv')}
M={(r['rule'],r['key'],r['policy']):r['members'].split() for r in read('audit1/transfer.csv')}
masks=read(cert/'replay/tables/masks.csv')
A=outcomes(panel(BANK,'fixed-year26'))
B=outcomes(panel(BANK,'fixed-year26-wmo'))
assert np.array_equal(A.target,B.target) and np.array_equal(A.y,B.y)
def independently(d,cut,ids):
 keep=~np.isin(d.ids,[-1]+ids)
 where=np.where(keep.any(1),keep.argmax(1),4)
 flag=(d.p[np.arange(len(where)),where]>np.repeat(cut,d.t,0)).reshape(2,d.t,6)
 return flag,3*flag[:,d.y[:d.t]==0].any(0).sum(0)
checked=0
for cap in (1,5,10):
 cut=comparison.fit(outcomes(panel(BANK,'fixed-valid24')),cap,False)
 for row in masks:
  if row['path']=='selection25':continue
  path=row['path'][:-2].replace('stress','shift')
  d=B if path=='iem' else A
  idx=int(row['offset'])
  ids=list(map(int,row['indices'].split()))
  flag,f=independently(d,cut,ids)
  pos=np.flatnonzero(d.y[:d.t])
  for gap in [1,8]:
   groups=np.split(pos,np.flatnonzero(np.diff(pos)>gap)+1)
   for first in [False,True]:
    rule=('continuous' if gap==1 else 'quiet24')+('-first-' if first else '-any-')+str(cap)
    hits=np.stack([flag[0,g[:1] if first else g[g-g[0]<=4]].any(0)|flag[1,g[:1] if first else g[g-g[0]<=12]].any(0) for g in groups])
    for k in ['U','Uplus']:
     u=48*hits.sum(0)-f
     if k=='Uplus':u+=48*hits[[max(d.kp[g])>=21 for g in groups]].sum(0)
     for meth in ('shared','intact'):
      v=max(u)-max(u[d.models.index(a)] for a in M[rule,k,meth])
      assert C[rule,k,meth,path,idx]==v,(rule,k,meth,path,idx,v,C[rule,k,meth,path,idx])
      checked+=1
assert checked==len(C)==3120
print('checked all',checked,'transfer scores and 5 CSV roundtrips')
