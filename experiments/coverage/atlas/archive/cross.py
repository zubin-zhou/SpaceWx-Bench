from history import *
import sys
sys.path.insert(0,str(E/'certify/options'))
import fit_csv
ref=rd('windows.csv')
def compare(d,other,rule,q,common):
 y=d.y;pos=y>=(15 if d.task=='R1' else 1)
 gs=response.episodes(pos) if d.task=='R1' else [np.array([i]) for i in np.flatnonzero(pos)]
 lead=np.array([24,48] if d.task=='R1' else [47.5,35.5,23.5])
 def opt(d,i,j):return {d.links[x][0]:v for x,v in zip(d.ids[i,j],d.v[i,j]) if x>=0}
 used=diff=0;flags=np.zeros(d.ids.shape[:2],bool);cov=flags.copy();available={}
 for i,j in np.ndindex(*flags.shape):
  a=opt(d,i,j);b=opt(other,i,j)
  if common:a={s:v for s,v in a.items() if s in b}
  if a:
   s=max(a);flags[i,j]=a[s]>q[j];cov[i,j]=1
   used+=len(a);diff+=sum(int(a[s]!=b[s]) for s in a if s in b)
  available[i,j]=a
 hits=covered=strong=0
 for g in gs:
  ok=[(i,j) for i in g for j in range(len(lead)) if lead[j]-3*(i-g[0])>=12]
  hit=any(flags[u] for u in ok);hits+=hit;covered+=any(cov[u] for u in ok)
  if max(y[g])>=21:
   strong+=hit
   if not common and d.t.period=='2024':
    # Every firing chain must lose its newest positive entries up to the first non-alerting one.
    must=set()
    while True:
     add=set()
     for i,j in ok:
      a=available[i,j];live=set(a)-must
      if live and a[max(live)]>q[j]:add.add(max(live))
     if not add:break
     must.update(add)
    mask=tuple(sorted(d.links.index(next(x for x in d.links if x[0]==s)) for s in must))
    assert bool(mask)==bool(hit)
    severe.append(dict(source=d.src,rule=rule,date=d.dates[g[0]],peak=max(y[g]),hit=int(hit),minimum=len(mask),runs=len(kp_stress.shape(mask,d.t)),slots=' '.join(sorted(must))))
 F=(3 if d.task=='R1' else 1)*flags[y==0 if d.task=='R2' else ~pos].any(1).sum()
 if not common and not grace:
  r,=[r for r in ref if (r['task'],r['source'],r['year'],r['rule'])==(d.task,d.src,d.t.period,rule)]
  assert (hits,F,covered,cov.sum())==tuple(int(r[k]) for k in ['H','F','covered','available'])
 out.append(dict(task=d.task,year=d.t.period,rule=rule,source=d.src,common=int(common),extra5=int(grace),linked=used,unequal_values=diff,available=cov.sum(),covered=covered,H=hits,F=F,strong_hit=strong))
def features(rows):
 x=np.asarray([[float(r[k]) for k in ['bulletin_kp','age_h']] for r in rows])
 return np.column_stack((x,x.prod(1)))
fit_csv.features=features
train=rd('options/train_options.csv')
assert len(train)==7852 and max(r['target_utc'] for r in train)<'2024'
for r in train:del r['native']
def brier(d):
 n=len(d.y);X=np.zeros((n,2,2,2));ok=d.ids[:,:,:2]>=0
 for j,h in enumerate([24,48]):
  T=[r for r in train if int(r['lead_h'])==h]
  Q=[];ii,kk=np.nonzero(ok[:,j,:])
  for i,k in zip(ii,kk):
   target=d.dates[i];s,file=d.links[d.ids[i,j,k]]
   issue=now(target)-hr(h);v=d.v[i,j,k]
   for a,b,f,z in K[d.src,target]:
    if f==file:assert a==s and z==v and now(b)<=issue;break
   else:raise ValueError(file)
   # Age uses printed and scheduled clocks. WMO affects eligibility only.
   printed=prints[file]
   Q.append(dict(bulletin_kp=v/3,age_h=(issue-now(max(s,printed))).total_seconds()/3600))
  for index,k in enumerate([1,3]):
   pred=fit_csv.predict(T,Q,k)
   X[ii,j,kk,index]=(pred-(d.y[ii]>=15))**2
 rng=np.random.default_rng(6100+int(d.t.period))
 m=n//8;assert m*8==n
 draws=((rng.integers(m,size=(999,(m+26)//27,1))+np.arange(27))%m).reshape(999,-1)[:,:m]
 for rank in [0,1]:
  count=ok[:,:,rank].reshape(m,-1).sum(1);S=X[:,:,rank,:].reshape(m,-1,2).sum(1)
  assert (count[draws].sum(1)>0).all()
  mean=S.sum(0)/count.sum()
  delta=(S[:,1]-S[:,0])[draws].sum(1)/count[draws].sum(1)
  lo,hi=np.quantile(delta,[.025,.975])
  gains.append(dict(source=d.src,year=d.t.period,rank=rank,n=count.sum(),days=(count>0).sum(),plain=mean[0],age=mean[1],difference=mean[1]-mean[0],lower=lo,upper=hi))
  for i in range(m):daily.append(dict(source=d.src,year=d.t.period,rank=rank,day=d.dates[8*i][:10],n=count[i],plain=S[i,0],age=S[i,1]))
prints={r['member']:r['issued_utc'] for r in wire if r['state']=='chosen'}
for f in ['kp/data/updates.csv','kp/data-2026/updates.csv']:
 for r in rd(E/f):
  if r['issued_utc'] and r['kp_thirds']:prints[r['file']]=r['issued_utc']
severe=[];out=[];gains=[];daily=[]
for task in ['R1','R2']:
 q=calib(panel('NOAA',2023,task))
 for y in [2024,2025,2026]:
  grace=False
  a,b=[panel(src,y,task) for src in ['NOAA','IEM']]
  assert a.dates==b.dates and np.array_equal(a.y,b.y)
  for d,o in [(a,b),(b,a)]:
   if task=='R1':brier(d)
   for name,z in [('cal23',q),('K5',np.array([14]*2)) if task=='R1' else ('P10',np.array([9]*3))]:
    for c in [0,1]:compare(d,o,name,z,c)
# For the R2 clock check shift NOAA availability back 5 minutes, never earlier than nominal slot.
grace=True
for key in list(F):
 if key[0]=='NOAA' and key[1][:4]>='2024':
  F[key]=[(s,max(s,stamp(now(b)-hr(5/60))),f,v) for s,b,f,v in F[key]]
days_orig=days
import history
history.days={'val':{},'2025':{},'2026':{}}
# Recreate extra-clock NOAA with its own source key so the original release comparison stays intact.
for key in list(F):
 if key[0]=='NOAA':F['extra',key[1]]=F[key]
for y in [2024,2025,2026]:
 a,b=panel('extra',y,'R2'),panel('IEM',y,'R2')
 a.src='NOAA'
 for d,o in [(a,b),(b,a)]:
  for c in [0,1]:compare(d,o,'cal23',q,c)
wr('common.csv',out);wr('severe.csv',severe);wr('brier.csv',gains);wr('days.csv',daily)
