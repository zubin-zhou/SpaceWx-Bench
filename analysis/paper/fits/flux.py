from pathlib import Path as P
import os,sys,csv,datetime as dt,hashlib,json,io,zipfile,collections
from types import SimpleNamespace as NS
w=P(__file__).resolve().parent
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['MKL_NUM_THREADS']='1'
import numpy as np
r=w.parents[2];ex=r/'experiments';gen=ex/'generalization';tr=gen/'transfer'
sys.path.insert(0,str(r))
from spacewx.selection import ridge
from spacewx.core import load_dataset,read
def sha(p):return hashlib.sha256(P(p).read_bytes()).hexdigest()
def rows(f):
 with P(f).open(encoding='utf-8-sig') as h:return list(csv.DictReader(h))
def save(name,a):
 with open(name+'.csv','w',encoding='utf8',newline='') as f:
  q=csv.DictWriter(f,fieldnames=list(a[0]),lineterminator='\n');q.writeheader();q.writerows(a)
def inp():
 with zipfile.ZipFile('inputs.zip') as z:
  data={k:z.read(k) for k in ['events.csv','target.csv']}
  for k,v in data.items():assert hashlib.sha256(v).hexdigest()==json.loads((tr/'inputs.json').read_bytes())[k]
  return [list(csv.DictReader(io.StringIO(b.decode()))) for b in data.values()]

from spacewx.development import history
from datetime import date,timedelta
D=timedelta(days=1)
def build():
 a,b=inp()
 stamps={q['file']:q['modified'] for q in rows(w.parent/'data/versions.csv') if q['verified']=='1'}
 assert len(stamps)==17
 ledger={}
 for e in a:
  if e['group'] not in ['N96','N15'] or e['status']!='ready':continue
  if e['day']>='2012-12-26' and e['group']=='N96':continue
  d=date.fromisoformat(e['day']);m=max(e['stamp'],e['second'])
  assert e['stamp'][:10]==e['day'] and d not in ledger
  ledger[d]=(m,int(e['x']),*[int(e[f'f{j}']) for j in (1,2,3)])
 data=[]
 for q in b:
  day=q['day']
  if not '1996-01-11'<=day<'2021' or not q['flux']:continue
  version=stamps.get(q['source'],q['version'])
  assert day<version<'2021-02-01'
  for j in (1,2,3):
   now=date.fromisoformat(day)-j*D;issue=str(now)+'T23:00:00Z'
   def available(k):
    u=ledger.get(now-k*D)
    return u if u and u[0]<=issue else None
   syn=available(0);p=available(j)
   x=[syn[1] if syn else np.nan,syn[j+1] if syn else np.nan,p[1] if p else np.nan,np.nan if syn else next((available(k)[1] for k in range(1,8) if available(k)),100),j*24-3]
   data.append((day,x,int(q['flux'])))
 t,X,y=map(np.array,zip(*data))
 s=next(load_dataset('D6').splits());tr=s.train
 z=t>='2015'
 assert np.array_equal(t[z],tr.target.astype('U10'))
 print('matching original',np.where(~np.isclose(X[z],tr.x,equal_nan=True))[0][:10],flush=True)
 for i in np.unique(np.where(~np.isclose(X[z],tr.x,equal_nan=True))[0])[:4]:print(history()[i],X[z][i])
 np.testing.assert_equal(X[z],tr.x);np.testing.assert_equal(y[z],tr.y)
 assert np.array_equal(t.reshape(-1,3)[:,0],np.unique(t)) and np.isfinite(np.where(np.isfinite(X[:,0]),X[:,0],X[:,3])).all()
 assert max(tr.target)<min(s.val.issue) and max(s.val.target)<min(s.test.issue)
 return s,t,X,y
def fit():
 s,t,X,y=build()
 import lightgbm as lgb
 assert lgb.__version__=='4.6.0'
 v=s.val;b=s.test
 records=[];stats=[];pred={}
 def off(x):return np.where(np.isfinite(x[:,0]),x[:,0],x[:,3])
 fixed=t>='2015';old=t<'2019';equal=old&(t>=np.unique(t[old])[-2192]);assert equal.sum()==fixed.sum()
 for name,idx in [('base',fixed),('peak',t>='2013'),('long',t>='1996'),('equal',equal),('long_low',(t>='1996')&(y<=165))]:
  xx=X[idx];yy=y[idx].astype(float);n=len(xx);wt=np.full(n,1/n)
  if name=='long_low':continue
  stats.append(dict(window=name,start=min(t[idx]),end=max(t[idx]),days=n//3,missing=int(np.isnan(xx[:,0]).sum()),over165=int((yy>165).sum()//3),maximum=max(yy),q95=np.quantile(yy,.95)))
  for method in ['lgb','ridge']:
   for mode in ['level','delta']:
    label=yy-(off(xx) if mode=='delta' else 0)
    tests=[];scores=[]
    for opt in ([7,15,31] if method=='lgb' else [.001,.1,1]):
     if method=='lgb':
      par=dict(objective='regression',learning_rate=.05,verbosity=-1,num_threads=3,seed=17,deterministic=True,force_col_wise=True,min_data_in_leaf=20,num_leaves=opt)
      model=lgb.train(par,lgb.Dataset(xx,label,weight=wt*n),num_boost_round=120)
      rep=lgb.Booster(model_str=model.model_to_string())
      def call(u):return model.predict(u,num_threads=3)
     else:
      fn=ridge(NS(x=xx,mask=np.isfinite(xx),weight=wt,y=label),opt,False)
      def call(u):return fn(NS(x=u))
     def out(u):return np.maximum(0,call(u)+(off(u) if mode=='delta' else 0))
     score=float(v.weight@abs(out(v.x)-v.y));scores.append(score)
     if method=='lgb':np.testing.assert_equal(call(b.x),rep.predict(b.x,num_threads=3))
     pr=out(b.x);assert np.isfinite(pr).all();tests.append(pr)
     records.append(dict(window=name,model=method,target=mode,option=opt,validation=score,pred_hash=hashlib.sha256(pr.tobytes()).hexdigest(),chosen=0))
    j=int(np.argmin(scores));records[len(records)-3+j]['chosen']=1
    if name=='base' and method=='lgb':
     ref=next(i for i in rows(w.parent/'data/fits.csv') if i['window']=='base' and i['target']==mode and i['model']=='lgb' and i['chosen']=='1')
     print('base validation',ref,scores,records[-3+j])
     assert ref['pred_hash']==records[-3+j]['pred_hash']
    for kind,q in [('pick',j),('fixed',0)]:pred['_'.join([name,method,mode,kind])]=tests[q]
 save('fits',records);save('training',stats)
 np.savez('pred.npz',issue=b.issue,target=b.target,lead=b.x[:,-1],**pred)
if __name__=='__main__':fit()
