import sys,importlib.util,hashlib,itertools
from pathlib import Path
base=Path(__file__).resolve().parent
cert=base.parent/'certify'
def module(name):
 spec=importlib.util.spec_from_file_location(name,cert/name/'run.py')
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
rs=module('rosters')
ar=module('replay')
from support import read,save,kp,np,player,scoring,score,objective,check,pairs
from tasks import BANK,outcomes,panel,Study,Events,contrast
from guarantees import compile_scores,opt
def exact(t,negative,key,members,refs):
 names=t.names
 p=compile_scores(t,objective(t.units,negative,t,key))
 replay=player(t,True)
 def val(m):
  return dict(zip(names,map(int,score(replay(m),key))))
 upper={}; masks={()}
 for r in refs:
  a,b=r['a'],r['b']
  upper[a,b]=int(r['high']);upper[b,a]=-int(r['low'])
  for side in ('low','high'):
   ids=tuple(map(int,r[side+'_ids'].split()))
   z=val(ids)
   assert z[a]-z[b]==int(r[side])
   masks.add(ids)
 assert len(upper)==30
 def loss(m):
  z=val(m)
  return max(z.values())-max(z[b] for b in members)
 best,wit=max((loss(m),m) for m in masks)
 scans=0
 for a in names:
  if a in members:continue
  bound=min(upper[a,b] for b in members)
  if bound>best:
   scans+=1
   v,m=rs.joint(t,p,a,members,best)
   if m is not None:
    check(t,m)
    assert v==val(m)[a]-max(val(m)[b] for b in members) and v<=bound
    if loss(m)>best:best,wit=loss(m),m
 if not best:wit=()
 assert loss(wit)==best
 return best,wit,scans
def main(out):
 out.mkdir()
 cells=[r for r in read(cert/'rosters/tables/cells.csv') if r['mode']=='original']
 grid=read(cert/'options/tables/grid/grid.csv')
 assert len(grid)==720
 def sub(rows,t,k):
  return [r for r in rows if r['period']==t.period and r['rule']==t.rule and r['key']==k]
 wire=outcomes(panel(BANK,'fixed-year26-wmo'))
 results=[];events=[];states=[];details=[]
 for rate in (1,5,10):
  for join,first in itertools.product([0,7],[False,True]):
   old,new=kp(rate=rate,join=join,first=first)
   source,gaps=ar.calendar(old,'25');dest,actual=ar.calendar(new,'26')
   shifts=ar.masks(dest,gaps,source,False)
   assert len(shifts)==63 and len(actual)==5 and len(gaps)==27
   assert wire.models==new.names and np.array_equal(wire.target,new.events.st.d.target)
   w=Events(Study(wire,np.asarray(new.q)),join,first)
   paths={'shift':(new.events,shifts),'delete':(new.events,{0:tuple(sorted(dest[x] for x in actual))}),'iem':(w,{0:()})}
   vals={}
   for tag,(ev,mm) in paths.items():
    allscores=[]
    for idx,ids in mm.items():
     z=ev.replay(ids)
     allscores.append(np.array([[z[n][k] for n in new.names] for k in ('all','strong','false')]))
    vals[tag]=np.array(allscores)
   for t in [old,new]:
    play=player(t,True)
    ev=t.events
    events.append(dict(rule=t.rule,period=t.period,events=len(ev.groups),strong=int(sum(ev.peak>=21))))
    # Independent single-service ranges verified by exact endpoints.
    probs=compile_scores(t,t.units)
    lo={a:opt(t,p,False)[0] for a,p in probs.items()}
    hi={a:opt(t,p,True)[0] for a,p in probs.items()}
    for a,b in itertools.combinations(sorted(t.names),2):
     p=contrast(probs[a],probs[b]);v=[]
     for high in [False,True]:
      value,m=opt(t,p,high)
      m=tuple(map(int,m));z=ev.replay(m)
      assert value==z[a]['all']-z[b]['all'];v.append(value)
     x,y=v
     assert lo[a]-hi[b]<=x<=p.gain<=y<=hi[a]-lo[b]
     states.append(dict(rule=t.rule,period=t.period,a=a,b=b,intact=p.gain,low=x,high=y,
         shared=int(x>0)-int(y<0),separate=int(lo[a]>hi[b])-int(lo[b]>hi[a]),flip=int(x<0<y),tie=int(x==0 or y==0)))
    if t is old and (join or first):continue
    if not join and not first:
     if t is new:neg=scoring(t,True)[1]
   for k in ['U','Uplus']:
    orig,=sub(cells,old,k);later,=sub(cells,new,k)
    # Reconstruct 2025 selection independently of all test scores.
    g25=sub(grid,old,k)
    zz=dict(zip(old.names,score(player(old,True)(()),k)))
    chosen=set(old.names)-{r['b'] for r in g25 if int(r['low'])>0}
    top=sorted(old.names,key=lambda n:(-zz[n],n))[:len(chosen)]
    assert sorted(chosen)==orig['shared'].split() and sorted(top)==orig['selected'].split()
    refs=sub(grid,new,k)
    cache={}
    for policy,members in [('shared',sorted(chosen)),('intact',sorted(top)),('selfcheck',later['selected'].split())]:
     m=tuple(members)
     if m not in cache:cache[m]=exact(new,neg,k,m,refs)
     best,ids,scans=cache[m]
     if policy=='selfcheck':
      assert best==int(later['loss']);continue
     r=dict(rule=new.rule,key=k,policy=policy,K=len(m),members=' '.join(m),two=best,ids=ar.tokens(ids),scans=scans)
     for tag,v in vals.items():
      u=48*(v[:,0]+int(k=='Uplus')*v[:,1])-v[:,2]
      loss=u.max(1)-u[:,[new.names.index(n) for n in m]].max(1)
      r[tag]=int(loss.max());r[tag+'_miss']=int(sum(loss>0))
      for idx,value in zip(paths[tag][1],loss):
       details.append(dict(rule=new.rule,key=k,policy=policy,path=tag,offset=idx,loss=int(value)))
     results.append(r)
   print(new.rule,'checked',flush=True)
 assert len(states)==360 and len(results)==48
 for name,data in [('transfer',results),('states',states),('events',events),('cases',details)]:save(out/(name+'.csv'),data)
if __name__=='__main__':main(Path(sys.argv[1]))
