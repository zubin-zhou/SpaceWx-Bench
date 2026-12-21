from collections import defaultdict
import itertools
import numpy as np, json, cross
from fit import read
def external():
 # Independent backward scan, oriented from the older endpoint of each triple.
 ref=read('cross3/pairs.csv');count=0
 for m in json.loads((cross.root/'reference/models.json').read_bytes()):
  if 'hash' not in m:continue
  task=m['task'];year=str(m['year'])
  rows=read(cross.root/(task+'.csv'))
  train=[r for r in rows if r['year'] in m['training']]
  test=[r for r in rows if r['year']==year]
  p=cross.learn(train,[{k:z for k,z in r.items() if k!='y'} for r in test])
  N=len(test)
  keys=sorted({(r['lane'],int(r['pos'])-i) for r in test for i in range(3)},reverse=True)
  ix={k:i for i,k in enumerate(keys)}
  groups=defaultdict(list)
  for i,row in enumerate(test):groups[ix[row['lane'],int(row['pos'])-2]].append(i)
  hs=sorted({r['lead'] for r in test})
  mu={h:np.mean([float(r['y']) for r in train if r['lead']==h] or [float(r['y']) for r in train]) for h in hs}
  l=len(hs)+1;K=len(keys)//20
  # Loss contributions indexed by exactly which of the three versions are gone.
  z=np.zeros((len(keys),8,l,4))
  for j,indices in groups.items():
   for i in indices:
    h=test[i]['lead']
    vals=np.vstack([p[:,i],np.full((1,4),mu[h])])
    err=abs(float(test[i]['y'])-vals)
    z[j,:,hs.index(h)+1]+=err;z[j,:,0]+=err
  A,B=zip(*list(itertools.permutations(range(4),2)))
  for kind,runs in [('two',2),('free',0)]:
   # Optimize oriented paired margins as differences in absolute errors.
   dp={0:np.full((runs+1,K+1,l,12),-np.inf)};dp[0][0,0]=0
   for i,(lane,stamp) in enumerate(keys):
    adjacent=i>0 and keys[i-1]==(lane,stamp+1)
    nxt={}
    for suffix,v in dp.items():
     for x in (0,1):
      r=int(runs and x and not (adjacent and (suffix&2)))
      code=suffix+4*x
      a=code>>1
      if a not in nxt:nxt[a]=np.full_like(v,-np.inf)
      b=nxt[a][r:,x:]
      delta=z[i,code][:,A]-z[i,code][:,B]
      np.maximum(b,v[:runs+1-r,:K+1-x]+delta,out=b)
    dp=nxt
   val=np.maximum.reduce(list(dp.values()))
   for row in ref:
    if (row['task'],row['year'],row['mode'])!=(task,year,kind):continue
    k=int(row['k']);v=val[:,:k+1].max((0,1))/N
    a,b=[cross.names.index(n) for n in row['pair'].split('>')]
    pairs=list(zip(A,B))
    i,j=pairs.index((a,b)),pairs.index((b,a))
    assert np.allclose([-v[0,i],v[0,j],-v[1:,i].sum()],[float(row[k]) for k in ['low','high','lead']],atol=1e-8,rtol=1e-9)
    count+=1
 assert count==264
 print('reverse cross-domain checks',count)

if __name__=='__main__':external()
