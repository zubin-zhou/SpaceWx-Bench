from history import *
import functools
out=[];bounds=[];events=[];slots=[];support=[]
verify=None
def run(d,label,q):
 t=d.t;isK=d.task=='R1'
 stamp0=dict(task=d.task,source=d.src,year=t.period,rule=label)
 valid=d.y>=0;pos=d.y>=(15 if isK else 1)
 neg=np.flatnonzero(valid&~pos)
 groups=response.episodes(pos) if isK else [np.array([i]) for i in np.flatnonzero(pos)]
 offsets=np.array([24,48]) if isK else np.array([47.5,35.5,23.5])
 falseweight=3 if isK else 1
 v=d.v>q[None,:,None]
 def options(g):
  return [(i,j) for i in g for j,h in enumerate(offsets) if h-(i-g[0])*3>=12]
 gs=[options(g) for g in groups]
 for g,calls in zip(groups,gs):
  events.append(dict(**stamp0,date=d.dates[g[0]],peak=int(d.y[g].max()),covered=int(any(d.ids[i,j,0]>=0 for i,j in calls)),hit=int(any(v[i,j,0] for i,j in calls)),reduced=int(any(v[i,j,0] for i,j in calls if j<len(offsets)-1)),notice=max([offsets[j]-(i-g[0])*3 for i,j in calls if v[i,j,0]] or [-1])))
 @functools.lru_cache(None)
 def play(mask):
  lost=np.zeros(t.n+1,bool);lost[-1]=1
  if mask:lost[list(mask)]=1
  avail=~lost[d.ids]
  chosen=np.take_along_axis(v,avail.argmax(2)[:,:,None],axis=2)[:,:,0]&avail.any(2)
  A=[]
  for b in [chosen,chosen.copy()]:
   if A:b[:,-1]=0
   hits=[any(b[i,j] for i,j in c) for c in gs]
   A.append((sum(hits),falseweight*b[neg].any(1).sum()))
  return np.array(A).T
 def unit(calls):
  keys=sorted(set(int(k) for i,j in calls for k in d.ids[i,j] if k>=0))
  a=np.zeros((1<<len(keys),2),bool)
  masks=np.arange(len(a))
  for i,j in calls:
   sel=np.zeros(len(a),bool)
   for k,f in reversed(list(enumerate(d.ids[i,j]))):
    if f>=0:sel[(masks&(1<<keys.index(f)))==0]=v[i,j,k]
   a[:,0]|=sel
   if j<len(offsets)-1:a[:,1]|=sel
  return tasks.unit(keys,a,'')
 hs=[unit(c) for c in gs];fs=[unit(options([i])) for i in neg]
 for u in fs:u.v*=falseweight
 if verify:verify(t,hs,fs,stamp0)
 (h,bh),(f,bf)=[p.raw(t,u,2) for u in (hs,fs)]
 assert np.array_equal(play(()),[bh,bf])
 tmp=[r for r in events if all(r[k]==v0 for k,v0 in stamp0.items())]
 row=dict(**stamp0,start=d.dates[0],stop=d.dates[-1],threshold=' '.join(map(str,q)),calendar=t.calendar,n=t.n,budget=t.cap,breaks=len(t.cuts),targets=len(d.y),valid=valid.sum(),neg=len(neg),calls=d.ids.shape[0]*len(q),available=(d.ids[:,:,0]>=0).sum(),all_calls=(d.ids[:,:,0]>=0).all(1).sum(),positive=len(gs),covered=sum(x['covered'] for x in tmp),strong=sum(x['peak']>=21 for x in tmp),strong_hit=sum(x['hit'] for x in tmp if x['peak']>=21),H=bh[0],F=bf[0],reducedH=bh[1],reducedF=bf[1])
 for key,D,base,k in [('H',h,bh,0),('F',f,bf,1)]:
  for what,x in [('all',0),('gain',1)]:
   a=D[:,:,0]-x*D[:,:,1];b=base[0]-x*base[1]
   vals=[]
   for sign in [1,-1]:
    dv,mask=p.solve(t,a*sign,t.cap,2)
    vv=play(mask)[k]
    assert vv[0]-x*vv[1]==b+dv*sign
    vals.append(int(b+dv*sign))
    bounds.append(dict(**stamp0,metric=key,comparison=what,end='low' if sign==1 else 'high',intact=b,result=vals[-1],ids=p.ids(mask)))
   assert vals[0]<=b<=vals[1] and min(vals)>=0
   row[key+what+'Min'],row[key+what+'Max']=vals
 out.append(row)
verify=getattr(sys.modules.get('history'),'verifier',None)
for task in ['R1','R2']:
 cal=panel('NOAA',2023,task);q=calib(cal)
 z=cal.v[:,:,0];neg=(cal.y>=0)&(cal.y<(15 if task=='R1' else 1))
 support.append(dict(task=task,targets=len(z),verified=(cal.y>=0).sum(),calls=z.size,covered=(z>=0).sum(),n=neg.sum(),alerts=(z[neg]>q).any(1).sum(),threshold=' '.join(map(str,q))))
 for year in [*range(2013,2019),2024,2025,2026]:
  for src in (['IEM'] if year<2019 else ['NOAA','IEM']):
   d=panel(src,year,task)
   slots.extend(dict(task=task,year=year,source=src,id=i,slot=s,file=f) for i,(s,f) in enumerate(d.links))
   if task=='R1':run(d,'K5',np.array([14,14]))
   else:
    run(d,'P10',np.array([9]*3));run(d,'P20',np.array([19]*3))
   if year>=2024:run(d,'cal23',q)
   print(task,src,year,len(d.links),flush=True)
wr('windows.csv',out);wr('history_bounds.csv',bounds);wr('events.csv',events);wr('slots.csv',slots);wr('calibration.csv',support)
