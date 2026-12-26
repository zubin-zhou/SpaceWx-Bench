"""From the extracted kit root run python example.py fresh_directory."""
from pathlib import Path
import csv,sys,subprocess,numpy as np
from types import SimpleNamespace as Obj
out=Path(sys.argv[1]).resolve();out.mkdir()
def call(cmd,*args):
 subprocess.run([sys.executable,'-B','experiments/certify/run.py',cmd,'R2',*args],check=True)
data=out/'data'
call('prepare','--out',data)
choices=[]
def reg(k,s,h,extra):
 def features(X):
  if k=='D6':return X[:,[0,2,1] if extra else [0,2]]
  return X.reshape(len(X),24,-1)[:,:,0][:,::-1]
 def split(a):
  X=features(a.x)
  J=np.isfinite(X[:,0])
  if h:J&=(a.x[:,4]==h)&np.isfinite(a.x[:,1])
  W=a.weight[J]
  return X[J],a.y[J],W/W.sum()
 x,y,w=split(s.train);v,z,g=split(s.val)
 def mean(a):return (a*w[:,None]).sum(0)
 mu=mean(np.nan_to_num(x))/np.maximum(mean(np.isfinite(x)),1e-10)
 def imp(a):return np.c_[np.where(np.isfinite(a),a,mu),np.isfinite(a)]
 b=mean(imp(x));sd=mean((imp(x)-b)**2)**.5;sd[sd<1e-8]=1
 def F(a):return (imp(a)-b)/sd
 A=F(x);base=y@w
 def estimate(lam):
  beta=np.linalg.solve(A.T@(A*w[:,None])+lam*np.eye(A.shape[1]),A.T@(w*(y-base)))
  return lambda X:base+F(features(X))@beta, (np.abs(base+F(v)@beta-z)**(1 if h else 2))@g
 tests=[(a,*estimate(a)) for a in [.001,.1,1.]]
 a,fn,loss=min(tests,key=lambda a:a[-1])
 choices.append(dict(task=k,fold=s.fold,lead=h,bulletin=extra,train=len(y),validation=len(z),penalty=a,loss=loss))
 return fn

def read(name):
 with (data/(name+'.csv')).open() as f:return list(csv.DictReader(f))
def X(rows):
 return np.array([[float(r[k] or 'nan') for k in ['current','forecast','prior']]+[0,int(r['lead_h'])] for r in rows])
def part(name):
 rows=read(name)
 return Obj(x=X(rows),y=np.array([float(r['y']) for r in rows]),weight=np.ones(len(rows))/len(rows))
s=Obj(train=part('train'),val=part('validation'),fold=0)
q=read('queries');x=X(q)
for extra,name in enumerate(['matched','with_bulletin']):
 y=np.full(len(q),np.nan)
 for h in [21,45,69]:
  j=x[:,4]==h
  y[j]=reg('D6',s,h,extra)(x[j])
 assert np.isfinite(y).all()
 with (out/(name+'.csv')).open('w',newline='') as f:
  writer=csv.writer(f);writer.writerow(['id','p']);writer.writerows((r['id'],v) for r,v in zip(q,y))
call('compare','--data',data,'--predictions',out/'with_bulletin.csv','--against',out/'matched.csv','--out',out/'report')
call('replay','--report',out/'report','--out',out/'replay')
with (out/'report/summary.csv').open() as f:r=next(csv.DictReader(f))
np.testing.assert_allclose([float(r[k]) for k in ('intact','low','high')],[.366819096,.270111633,.490318426],atol=1e-7,rtol=0)
print('Verified MAE reduction in sfu',r['intact'],r['low'],r['high'])
