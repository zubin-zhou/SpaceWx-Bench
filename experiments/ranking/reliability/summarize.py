from transfer import *
from collections import Counter,defaultdict
from guarantees import reverse
out=Path(sys.argv[1])
m=read(out/'transfer.csv')
c=read(out/'cases.csv')
res=read(out/'states.csv')
old=read(cert/'tables/pairs.csv')+read(cert/'tables/sensitivity.csv')
obs=[r for r in old if r['task']=='KP']
cells=[r for r in read(cert/'rosters/tables/cells.csv') if r['mode']=='original']
def idx(r):return (r['rule'],r['period'],*sorted([r['a'],r['b']]))
by={idx(r):r for r in res}
for r in obs:
 a=by[idx(r)]
 sign=1 if r['a']==a['a'] else -1
 assert [int(a[k]) for k in ('low','high')]==sorted(sign*int(r[k]) for k in ('low','high'))
print('paired endpoints checked',len(obs))
effects=[];summary=[];cross=[];transfer=[]
for rate,join,first in itertools.product([5,1,10],['continuous','quiet24'],['any','first']):
 rule=f'{join}-{first}-{rate}'
 sub=[r for r in res if r['rule']==rule]
 assert len(sub)==30
 loss=[int(r['loss']) for r in cells if r['rule']==rule]
 counts=dict(rule=rule,intact=sum(int(r['intact'])!=0 for r in sub),separate=sum(abs(int(r['separate'])) for r in sub),shared=sum(abs(int(r['shared'])) for r in sub),flip=sum(int(r['flip']) for r in sub),tie=sum(int(r['tie']) for r in sub),losses=sum(l>0 for l in loss))
 assert counts['shared']+counts['flip']+counts['tie']==30
 print(*counts.values())
 summary.append(counts)
 for factor,target in [('group',f'quiet24-{first}-{rate}'),('timing',f'{join}-first-{rate}'),('alarm1',f'{join}-{first}-1'),('alarm10',f'{join}-{first}-10')]:
  if (factor.startswith('alarm') and rate!=5) or rule==target:continue
  changes=Counter()
  for r in sub:
   u=int(r['shared']); v=int(by[(target,*idx(r)[1:])]['shared'])
   label='opposite' if u*v<0 else ('retained' if u and v else 'lost' if u else 'new' if v else 'neither')
   changes[label]+=1
  effects.append(dict(factor=factor,source=rule,target=target,**{k:changes[k] for k in ['opposite','retained','lost','new','neither']}))
 for key in ['U','Uplus']:
  a,b=[r for r in m if r['rule']==rule and r['key']==key]
  assert a['policy']=='shared' and b['policy']=='intact' and a['K']==b['K']
  z=dict(rule=rule,key=key,K=a['K'],different=int(a['members']!=b['members']))
  for path in ('two','shift','delete','iem'):
   z[path]=int(b[path])-int(a[path])
  for path in ('shift','delete','iem'):
   ac,bc=[[int(r['loss']) for r in c if (r['rule'],r['key'],r['policy'],r['path'])==(rule,key,p,path)] for p in ['shared','intact']]
   assert len(ac)==len(bc)==(63 if path=='shift' else 1)
   z[path+'_better']=sum(i<j for i,j in zip(ac,bc))
   z[path+'_worse']=sum(i>j for i,j in zip(ac,bc))
  transfer.append(z)
for a in effects:
 if a['source']=='continuous-any-5':print(a)
for k in ('two','shift','delete','iem','shift_better','shift_worse'):print(k,Counter(z[k] for z in transfer))
save(out/'delta.csv',transfer); save(out/'effects.csv',effects);save(out/'rules.csv',summary)
for rate in (1,5,10):
 for method in ['separate','shared']:
  d=Counter((r['period'],r['a'],r['b'],r[method]) for r in res if r['rule'].endswith('-'+str(rate)) and int(r[method]))
  print('all four',rate,method,[k for k,v in d.items() if v==4])
for rate,join,first in itertools.product([1,5,10],[0,7],[False,True]):
 old,new=kp(rate=rate,join=join,first=first)
 for t in [old,new]:
  ij=list(itertools.combinations(range(6),2))
  for (i,j),(lo,hi) in zip(ij,reverse(t,ij),strict=True):
   a,b=t.names[i],t.names[j]
   r=by[(t.rule,t.period,*sorted([a,b]))]
   assert [int(r['low']),int(r['high'])]==([lo,hi] if a<b else [-hi,-lo])
 for r in m:
  if r['rule']!=new.rule:continue
  ids=tuple(map(int,r['ids'].split()))
  check(new,ids)
  h,f,_=ar.score(new.events,ids,True)
  u=48*(h.sum(0)+int(r['key']=='Uplus')*h[new.events.peak>=21].sum(0))-f
  assert max(u)-max(u[new.names.index(n)] for n in r['members'].split())==int(r['two'])
print('reverse checked 360 intervals; 48 later losses attained')
