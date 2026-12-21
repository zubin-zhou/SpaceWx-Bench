from transfer import *
import json
from copy import copy
import entrant,comparison
from support import roster
names=['tab','patch','invert','text','multi']
seeds=[17,43,101]
q=read('options/query_options.csv')
data=[outcomes(panel(BANK,n)) for n in entrant.PANELS]
idx={r['id']:j for j,r in enumerate(q)}
indices=[]
for d in data:
 i,k=np.nonzero(d.ids>=0)
 loc=np.array([idx[entrant.query_id(d.name,d,a,b)] for a,b in zip(i,k)])
 indices.append((i,k,loc))
assert sorted(np.concatenate([ix[2] for ix in indices]))==list(range(29868))
def raw(seed,kind,cpu):
 with np.load(base/'forecasts.npz',allow_pickle=False) as db:
  v=db[str(seed)+'_'+kind+('_cpu' if cpu else '')].astype(float)
 assert v.shape==(len(q),) and np.all((v>=0)&(v<=1))
 return v
def panels(cpu=False,seed=None):
 ds=[copy(d) for d in data]
 for d in ds:d.models=d.models.copy()
 for name in names:
  v=np.mean([raw(s,name,cpu) for s in ([seed] if seed else seeds)],axis=0)
  for d,(i,k,loc) in zip(ds,indices):
   p=d.p[:,:,5].copy();p[i,k]=v[loc]
   comparison.append(d,name,p)
 return ds
def mse(d):
 assert np.all(d.y[:d.t]==d.y[d.t:]) and np.all(d.lead[:d.t]==24)
 return ((d.p[:,0]-d.y[:,None])**2).reshape(2,-1,d.m)
def main(out):
 out.mkdir()
 ds=panels();cpu=panels(True)
 init=ds[0];scores=[];ci=[];alerts=[];rosters=[];edges=[];checks=[]
 for seed in [0,*seeds]:
  for d in panels(seed=seed or None):
   err=mse(d)
   for j,n in enumerate(d.models):
    if seed and n not in names:continue
    scores.append(dict(panel=d.name,seed=seed,model=n,n=d.t*2,h24=err[0,:,j].mean(),h48=err[1,:,j].mean(),avg=err[:,:,j].mean()))
 for d in ds[1:]:
  err=mse(d);nd=d.t//8
  assert nd*8==d.t and len(set(str(a)[:10] for a in d.target))==nd
  z=err.reshape(2,nd,8,d.m).mean((0,2))
  rng=np.random.default_rng(20261218)
  idx=((rng.integers(nd,size=(2000,(nd+27)//28,1))+np.arange(28))%nd).reshape(2000,-1)[:,:nd]
  sims=z[idx].mean(1)
  for a,b in itertools.combinations(d.models,2):
   if b not in names:continue
   i,j=d.models.index(a),d.models.index(b)
   l,h=np.quantile(sims[:,j]-sims[:,i],[.025,.975])
   ci.append(dict(panel=d.name,model=b,vs=a,delta=z[:,j].mean()-z[:,i].mean(),low=l,high=h))
 for rate in [5,1]:
  cut=comparison.fit(init,rate,False)
  cc=comparison.fit(cpu[0],rate,False)
  for d,dc in zip(ds,cpu):
   aa=d.p>np.repeat(cut,d.t,axis=0)[:,None,:];bb=dc.p>np.repeat(cc,d.t,axis=0)[:,None,:]
   legal=np.column_stack([d.ids>=0,np.ones(2*d.t,bool)])
   for i,n in enumerate(d.models[6:],6):
    changes=int(np.sum((aa[:,:,i]!=bb[:,:,i])&legal))
    checks.append(dict(rate=rate,panel=d.name,model=n,maxdiff=np.abs(d.p[:,:,i]-dc.p[:,:,i]).max(),alert_changes=changes,primary_changes=int(np.sum(aa[:,0,i]!=bb[:,0,i]))))
  for j,(d,t0) in enumerate(zip(ds[1:],kp(rate=rate))):
   assert np.allclose(cut[:,:6],t0.q,atol=0,rtol=0)
   assert np.array_equal(d.ids,t0.events.st.d.ids)
   t0.events.st.d=d;t0.names=d.models
   for first in [False,True]:
    t=rs.alerts(t0,cut,0,first)
    t.rule=t.events.tag+'-'+str(rate)
    if not first:negative=scoring(t,True)[1]
    play=player(t,True)
    h,s,f=play(())
    for i,n in enumerate(t.names):alerts.append(dict(period=t.period,rule=t.rule,model=n,hits=h[i],false=f[i],utility=48*h[i]-f[i],q24=cut[0,i],q48=cut[1,i]))
    for k in ['H','U']:
     u=objective(t.units,negative,t,k)
     results=pairs(t,u,play,k)
     assert len(results)==55
     edges.extend([dict(rule=t.rule,**r) for r in results])
     for size in [6,11]:
      pool=t.names[:size];sub=[r for r in results if r['a'] in pool and r['b'] in pool]
      rosters.append(dict(period=t.period,rule=t.rule,key=k,n=size,nind=sum(r['independent']>0 for r in sub),nshared=sum(r['low']>0 for r in sub),ind=roster(pool,sub,'independent'),shared=roster(pool,sub,'low')))
    print(t.rule,t.period,flush=True)
 for k,v in [('brier',scores),('intervals',ci),('alerts',alerts),('rosters',rosters),('pairs',edges),('precision',checks)]:save(out/(k+'.csv'),v)
if __name__=='__main__':main(Path(sys.argv[1]))
