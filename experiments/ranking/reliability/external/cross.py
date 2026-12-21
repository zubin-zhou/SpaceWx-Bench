import csv,json,sys,io,hashlib,itertools
from pathlib import Path
import numpy as np
root=Path.cwd()
sys.path.insert(0,str(root))
from fit import learn,read
from solver import dp
from tape import tape,names
from prepare import dump
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
assert __debug__
def two(v,K):
 # forward scan with suffix state (previous two release flags), run count, budget
 n,_,h,m=v.shape
 a=np.full((K+1,3,4,h*m),-np.inf);a[0,0,0]=0
 history=[]
 for row in v.reshape(n,8,h*m):
  b=np.full_like(a,-np.inf)
  take=np.zeros_like(a,dtype=bool)
  for s in range(4):
   x=s&1; add=int(s==1)
   prev=s>>1
   l=a[:K+1-x,:3-add,prev]+row[s]
   r=a[:K+1-x,:3-add,prev+2]+row[s+4]
   take[x:,add:,s]=r>l
   b[x:,add:,s]=np.maximum(l,r)
  a=b;history.append(take)
 def solve(k):
  values=a[:k+1].reshape(-1,h*m)
  last=values.argmax(0);mx=values[last,np.arange(h*m)].reshape(h,m)
  masks=[]
  for j,u in enumerate(last):
   count,r,s=np.unravel_index(u,(k+1,3,4))
   chosen=[]
   for i in reversed(range(n)):
    high=history[i][count,r,s,j]
    if s&1:chosen.append(i)
    count-=s&1;r-=int(s==1);s=(s>>1)+2*int(high)
   assert not(count or r or s)
   masks.append(chosen[::-1])
  return mx,masks
 return solve
def fold(rows,train,p,task,year,small=False):
 ids,ok,q,leads,hh,y,v,loss=tape(rows,p)
 n=len(rows);N=int(ok.sum());K=min(4,N) if small else N//20
 # shared terminal from the same permitted pre-test histories
 common=np.array([np.mean([float(r['y']) for r in train if int(r['lead'])==h] or [float(r['y']) for r in train]) for h in hh])
 base=v[:,0,0].sum(0)
 for j,h in enumerate(hh):
  ix=leads==h
  v[q[ix],7,j+1,:]=abs(y[ix]-common[j])[:,None]
 v[:,:,0]=v[:,:,1:].sum(2)
 d=v.copy();d[:,7]=0
 pairs=[(i,j) if base[i]<=base[j] else (j,i) for i,j in itertools.combinations(range(4),2)]
 A,B=zip(*pairs)
 def stack(v,d):
  g=v[...,A]-v[...,B]
  return np.concatenate([v,-v,d,-d,g,-g],axis=-1)
 val=stack(v,d);val[~ok,1::2]=-np.inf
 def direct(mask):
  assert all(ok[i] for i in mask)
  pat=sum(np.isin(q-j,mask).astype(int)<<j for j in range(3))
  preds=p[np.minimum(pat,6),np.arange(n)].copy()
  for j,h in enumerate(hh):preds[(leads==h)&(pat==7)]=common[j]
  err=abs(preds-y[:,None])
  def total(z):return np.array([z.sum(0)]+[z[leads==h].sum(0) for h in hh])
  return stack(total(err),total(err*(pat!=7)[:,None]))
 if small:
  brute=np.full(val.shape[2:],-np.inf);free=brute.copy();count=0
  for k in range(K+1):
   for mask in itertools.combinations(np.flatnonzero(ok),k):
    z=direct(mask);count+=1;free=np.maximum(free,z)
    if sum(i-1 not in mask for i in mask)<=2:brute=np.maximum(brute,z)
  assert np.allclose(two(val,K)(K)[0],brute,rtol=1e-10,atol=1e-7)
  assert np.allclose(dp(val,K)(K)[0],free,rtol=1e-10,atol=1e-7)
  return count
 prior=val.copy();prior[np.unique(q),7]=-np.inf
 for kind,solve in [('prior',dp(prior,K)),('two',two(val,K)),('free',dp(val,K))]:
  for pct in [1,5]:
   k=pct*N//100
   z,masks=solve(k)
   for j,mask in enumerate(masks):
    h,c=divmod(j,z.shape[1])
    assert len(mask)<=k and (kind!='two' or sum(i-1 not in mask for i in mask)<=2)
    assert abs(direct(mask)[h,c]-z[h,c])<1e-5
   def label(mask):return ' '.join(str(ids[i][0])+'@'+str(ids[i][1]) for i in mask)
   for j,(x,t) in enumerate(pairs):
    lo,hi=-z[0,16+j],z[0,22+j]
    sep=-z[0,x]-z[0,4+t];center=-z[0,8+x]-z[0,12+t];split=-z[1:,16+j].sum()
    assert max(sep,center,split)<=lo+1e-5 and lo-1e-5<=base[t]-base[x]<=hi+1e-5
    pair=names[x]+'>'+names[t]
    if kind=='prior':
     r=lookup[task,year,pct,pair]
     for a,b in [('joint',lo),('upper',hi),('solo',sep),('lead',split)]:assert abs(float(r[a])-100*b/base[0])<1e-6,(task,year,pct,pair,a,r[a],b/n)
    floor=base[0]*.01
    hit=max(x,t)>=2
    output.append(dict(task=task,year=year,pct=pct,mode=kind,rows=n,N=N,k=k,pair=pair,ref=base[0]/n,intact=(base[t]-base[x])/n,
                       separate=sep/n,center=center/n,lead=split/n,low=lo/n,high=hi/n,rel=lo/base[0],extra=int(lo>1e-9*base[0] and sep<=1e-9*base[0]),
                       gate=int(hit and lo>=floor and max(sep,center,split)<=1e-9*base[0]),worst=label(masks[16+j]),best=label(masks[22+j])))
def main(folder):
 global lookup,output
 folder.mkdir()
 for f,v in json.loads((Path(__file__).parent/'pins.json').read_bytes()).items():
  assert sha(root/f)==v,f
 ref=read(root/'reference/pairs.csv')
 lookup={(r['task'],int(r['year']),int(r['pct']),r['winner']+'>'+r['other']):r for r in ref}
 output=[];proof=[]
 for m in json.loads((root/'reference/models.json').read_bytes()):
  task=m['task'];y=m['year']
  coverage=read(root/(task+'-coverage.csv'))
  years=[r['year'] for r in coverage if int(r['year'])<=y-2 and r['last']<str(y)+'-01-01' and int(r['used'])>=100 and r.get('complete','1')=='1'][-2:]
  assert years==m['training']
  if 'hash' not in m:
   assert not years and y==2019;continue
  data=read(root/(task+'.csv'));train=[r for r in data if r['year'] in years];rows=[r for r in data if int(r['year'])==y]
  assert len(train)==m['n'] and len(rows)==m['test']
  pred=learn(train,[{k:v for k,v in r.items() if k!='y'} for r in rows])
  buf=io.BytesIO();np.save(buf,pred,allow_pickle=False)
  assert hashlib.sha256(buf.getvalue()).hexdigest()==m['hash'],(task,y)
  small=fold(rows[:12],train,pred[:,:12],task,y,True)
  fold(rows,train,pred,task,y)
  proof.append(dict(task=task,year=y,train=' '.join(years),test=len(rows),hash=m['hash'],brute=small))
  print(task,y,small,'ok',flush=True)
 assert len(output)==396
 dump(folder/'pairs.csv',output);dump(folder/'proof.csv',proof)
if __name__=='__main__':main(Path(sys.argv[1]))
