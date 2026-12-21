from core import *
from outage import joint
import itertools
trace=[]
ds=p.panels();q=tasks.joint_cut(ds[0])
for orig,d in zip(tasks.kp(),ds[1:]):
 orig.events.st.d=d;orig.names=d.models
 t=rs.alerts(orig,q,0,False)
 ix,gaps=ar.calendar(t,t.period[-2:])
 mask=tuple(sorted(ix[x] for x in gaps))
 ev=t.events
 def direct(ids):
  alive=(d.ids>=0)&~np.isin(d.ids,ids)
  rank=np.where(alive.any(1),alive.argmax(1),4)
  flags=ev.alert[np.arange(2*d.t),rank].reshape(2,d.t,d.m)
  false=flags.any(0)&(d.y[:d.t]==0)[:,None]
  hits={}
  for h in [6,12,24]:
   hits[h]=np.stack([np.any([flags[a,i] for i in g for a in range(2) if 24*(a+1)-3*(i-g[0])>=h],axis=0) for g in ev.groups])
   assert np.array_equal(hits[h].sum(0),joint(t)(ids)[h])
  return hits[12],false
 old=direct(());new=direct(mask)
 for label,v,z,keys in zip(['H','negative_bin'],old,new,[ev.names,d.target[:d.t]]):
  for i,j in zip(*np.nonzero(v!=z)):
   trace.append(dict(year=t.period,kind=label,unit=keys[i],name=t.names[j],before=int(v[i,j]),after=int(z[i,j])))
wr('actual_changes.csv',trace)
assert len(trace)
# Construct all loss subsets among the timely calls of the two selected strong events.
from history import panel,hr,stamp,response
res=[]
for src in ['NOAA','IEM']:
 d=panel(src,2024,'R1')
 for row in rd('severe.csv'):
  if row['source']!=src or row['rule']!='K5' or not int(row['hit']):continue
  g,=[g for g in response.episodes(d.y>=15) if d.dates[g[0]]==row['date']]
  use=[(i,j) for i in g for j in [0,1] if 24*(j+1)-3*(i-g[0])>=12]
  keys=sorted({x for i,j in use for x in d.ids[i,j] if x>=0})
  def test(mask):
   alerts=[]
   for i,j in use:
    for f,v in zip(d.ids[i,j],d.v[i,j]):
     if f<0 or f in mask:continue
     if v>=15:alerts.append((24*(j+1)-3*(i-g[0]),d.links[f][0],int(v)))
     break
   return alerts
  notices=test(())
  minimum=next(mask for k in range(len(keys)+1) for mask in itertools.combinations(keys,k) if not test(mask))
  assert len(minimum)==int(row['minimum']) and ' '.join(d.links[j][0] for j in minimum)==row['slots']
  res.append(dict(source=src,date=row['date'],notice=max(x[0] for x in notices),files=len(minimum),slots=row['slots']))
wr('enumerated.csv',res)
print(res)
