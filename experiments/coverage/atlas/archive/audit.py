from core import *
import outage
from collections import defaultdict
rows=rd('roster.csv');out=[];refs={}
for r in rd(E/'unified/matrix/out/pairs.csv'):
 if r['task']=='KP' and r['protocol']=='joint5' and (r['runs']=='archive' or (r['runs']=='2' and r['pct']=='5')):
  refs[r['period'],r['metric'],'rotate' if r['runs']=='archive' else 'default',r['a'],r['b']]=tuple(map(int,[r['intact'],r['low'],r['high']]))
stats=defaultdict(list);seen=set()
for r in rows:
 y,f,n,k,a,b=[r[x] for x in ('year','family','notice','metric','a','b')]
 i,l,h,x=[int(r[s]) for s in ('intact','low','high','actual')]
 if k in ['H','U48'] and n=='12' and f in ['default','rotate']:
  ix=y,k[0],f,a,b
  assert refs[ix]==(i,l,h),(ix,refs[ix],(i,l,h))
  seen.add(ix)
 if f in ['rotate','matchedFree']:assert l<=x<=h
 stats[y,f,n,k].append([int(l>0 or h<0),int(l<0<h),h-l,int(x*i<0),int(x!=i),int(x==0 and i!=0),int(x!=0 and i==0),int(r['opposite'])>0])
assert len(seen)==440
for (y,f,n,k),arr in stats.items():
 assert len(arr)==55
 s,v,w,r,c,drop,gain,opp=np.sum(arr,axis=0)
 out.append(dict(year=y,family=f,notice=n,metric=k,strict=s,both=v,tie=55-s-v,actual_reversals=r,actual_change=c,actual_ties=drop,actual_new=gain,rotations_opposite=opp))
wr('summary.csv',out)
for nam in ['age','control','roster']:
 for r in rd(nam+'.csv'):
  for end,prefix in [('low','l'),('high','h')]:
   h=int(r[prefix+'Ha'])-int(r[prefix+'Hb']);f=int(r[prefix+'Fa'])-int(r[prefix+'Fb'])
   k=r['metric']
   assert int(r[end])==(h if k=='H' else f if k=='F' else int(k[1:])*h-f)
print('440 original intervals and all endpoint H/F sums agree.')
z=[]
for t in tasks.kp(joint=True):
 d=t.events.st.d
 y=t.period;w=tasks.outcomes(tasks.panel(tasks.BANK,'fixed-year'+y[-2:]+'-wmo'))
 assert np.array_equal(w.target,d.target) and w.models==d.models and np.array_equal(w.kp,d.kp)
 ev=tasks.Events(tasks.Study(w,t.events.st.q),0,False)
 rr=next(r for r in rd('masks.csv') if r['year']==y and r['offset']=='0')
 mask=tuple(map(int,rr['lost'].split()))
 for source,events,ids in [('NOAA',t.events,()),('drop',t.events,mask),('IEM',ev,())]:
  a=events.replay(ids)
  for name in t.names:
   h,f=a[name]['all'],a[name]['false']
   if source!='IEM':
    r,=[r for r in rd('shifted.csv') if r['name']==name and r['year']==y and r['offset']==('0' if ids else '-1')]
    assert (h,f)==(int(r['H']),int(r['F']))
   z.append(dict(year=y,source=source,name=name,H=h,F=f,U48=48*h-f))
wr('wire.csv',z)
for y in ['2025','2026']:
 for a in out:
  if a['year']==y and a['notice']=='12' and a['metric'] in ['H','U48']:print(y,a['metric'],a['family'],*[a[k] for k in ['strict','both','actual_reversals','actual_change','rotations_opposite']])
