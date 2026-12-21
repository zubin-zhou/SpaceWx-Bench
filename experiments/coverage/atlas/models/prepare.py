from pathlib import Path
import csv,sys,os,json
import numpy as np
repo=Path(os.environ['REP'])
sys.path.insert(0,str(repo/'experiments/neural'))
from compare import panels,load_dataset,SCALAR,PROB
from spacewx.selection import ridge
def write(path,rows):
 with open(path,'w',newline='') as h:
  w=csv.DictWriter(h,list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
def loss(k,v,p):
 return v.weight@(np.abs(v.y-p) if k=='D6' else (v.y-p)**2)
def get(k):
 sys.path.insert(0,str(repo/'experiments/controls'))
 from controlled import Controlled
 d=Controlled(k) if k in PROB else load_dataset(k,Path('local')/k if k in SCALAR else None)
 return d,list(d.splits())
if __name__=='__main__':
 folder=Path('private');folder.mkdir(exist_ok=True)
 rows=[]
 for k in ['D1','D2','D3','D4','D5','D6','KP']:
  ds,parts=get(k)
  for s in parts:
   a,v,b=s.train,s.val,s.test
   assert b.y is None and max(a.target)<min(v.issue) and max(v.target)<min(b.issue)
   assert np.isclose(a.weight.sum(),1) and np.isclose(v.weight.sum(),1)
   candidates=[]
   for alpha in [.001,.1,1.]:
    f=ridge(a,alpha,k in PROB)
    candidates.append((loss(k,v,f(v)),alpha,f))
   err,alpha,f=min(candidates); rr=f(b)
   if k=='D6':rr=np.maximum(rr,0)
   prefix=k+'_'+s.fold
   np.savez(folder/(prefix+'.npz'),x=a.x,y=a.y,w=a.weight,V=v.x,Y=v.y,W=v.weight,T=b.x,columns=a.columns,reference=rr)
   rows.append(dict(task=k,fold=s.fold,prefix=prefix,train=len(a),validation=len(v),test=len(b),alpha=alpha,val=err))
 assert sum(r['test'] for r in rows)==67028 and len(rows)==13
 write('splits.csv',rows)
