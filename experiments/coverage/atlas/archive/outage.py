from core import *
from functools import lru_cache
def tables(t,chain,notice):
 ev=t.events;d=ev.st.d
 h,f=p.scoring(t,chain)
 if notice!=12:
  assert chain
  h=[]
  for g,label in zip(ev.groups,ev.names):
   use=[i+off for off,lead in [(0,24),(d.t,48)] for i in g if lead-3*(i-g[0])>=notice]
   keys=sorted(set(map(int,d.ids[use].flat))-{-1})
   masks=np.arange(1<<len(keys))
   a=np.zeros((len(masks),d.m),bool)
   for i in use:
    k=np.full(len(masks),4)
    for x in reversed(range(d.length[i])):k[(masks & (1<<keys.index(d.ids[i,x])))==0]=x
    a|=ev.alert[i,k]
   h.append(tasks.unit(keys,a,label))
 return [p.raw(t,u,d.m) for u in (h,f)]
def joint(t,chain=True):
 ev=t.events;d=ev.st.d;ix=np.arange(2*d.t)
 @lru_cache(5000)
 def play(mask):
  lost=np.zeros(t.n+1,bool);lost[-1]=1
  if mask:lost[list(mask)]=1
  avail=~lost[d.ids]
  if not chain:avail[:,1:]=0
  rank=np.where(avail.any(1),avail.argmax(1),4)
  flags=ev.alert[ix,rank].reshape(2,d.t,d.m)
  true=flags[:,ev.idx]
  lead=np.array([24,48])[:,None,None]-ev.delta[None,:,None]
  notice=np.maximum.reduceat(np.where(true,lead,-999).max(0),ev.reduce,axis=0)
  F=3*flags[:,d.y[:d.t]==0].any(0).sum(0)
  return {j:(notice>=j).sum(0) for j in [6,12,24]}|{'F':F}
 return play
def val(a,key,notice=12):
 if key=='F':return a['F']
 if key=='H':return a[notice]
 return int(key[1:])*a[notice]-a['F']
def compute(t,mode,chain=True):
 y=t.period;play=joint(t,chain);d=t.events.st.d
 base=play(())
 std=mode=='standard'
 chosen=list(itertools.combinations(range(11),2)) if std else [(7,6)]
 for j in (range(11) if std else [6,7]):
  fixed.append(dict(mode=mode,year=y,name=t.names[j],q24=t.q[0][j],q48=t.q[1][j],H6=base[6][j],H=base[12][j],H24=base[24][j],F=base['F'][j],U48=val(base,'U48')[j]))
 if chain:
  ix,gaps=ar.calendar(t,y[-2:]);real=tuple(sorted(ix[i] for i in gaps));masks=kp_stress.rolls(t,ix,real);K=len(real)
  assert (K,len(masks))==((27,280) if y=='2025' else (5,266))
  samples=[()]+list(masks)
  if std:
   for k,m in enumerate(samples):
    a=play(m)
    if k<2:
     z=t.events.replay(m)
     for j,n in enumerate(t.names):
      assert (a[12][j],a['F'][j])==(z[n]['all'],z[n]['false'])
    histories.append(dict(year=y,offset=masks.get(m,-1),lost=p.ids(m),runs=p.ids(kp_stress.shape(m,t)),files=' '.join(t.files[i] for i in m)))
    for j,n in enumerate(t.names):obs.append(dict(year=y,offset=masks.get(m,-1),name=n,H6=a[6][j],H=a[12][j],H24=a[24][j],F=a['F'][j],U48=val(a,'U48')[j]))
  if not std:
   for m in samples:
    a=play(m)
    ordinary.append(dict(year=y,offset=masks.get(m,-1),H0=a[12][6],H1=a[12][7],F0=a['F'][6],F1=a['F'][7],dU48=np.diff(val(a,'U48')[6:])[0]))
 for notice in ([12,6,24] if std else [12]):
  (H,bh),(N,bn)=tables(t,chain,notice)
  assert np.array_equal(bh,base[notice]) and np.array_equal(bn,-base['F'])
  S=max(H.shape[1],N.shape[1])
  H,N=[np.tile(v,(1,S//v.shape[1],1)) for v in (H,N)]
  for metric in (['H','U48','U24','U96']+([] if std else ['F']) if notice==12 else ['H','U48']):
   D=H if metric=='H' else -N if metric=='F' else H*int(metric[1:])+N
   intact=val(base,metric,notice)
   families=[('default',t.cap,2)]
   if chain:
    families+=[('rotate',K,-1)]
    if std and metric in ['H','U48'] and notice==12:families+=[('matched2',K,2),('matchedFree',K,0)]
    M=np.stack([val(play(m),metric,notice) for m in samples])
   for family,budget,runs in families:
    for i,j in chosen:
     intactdiff=int(intact[i]-intact[j])
     def end(sign):
      if runs==-1:
       scores=M[:,i]-M[:,j];k=np.argmin(sign*scores);return int(scores[k]),samples[k]
      delta,m=p.solve(t,sign*(D[:,:,i]-D[:,:,j]),budget,runs)
      v=val(play(m),metric,notice)
      assert v[i]-v[j]==intactdiff+sign*delta
      return int(v[i]-v[j]),m
     lo,l=end(1);hi,h=end(-1);assert lo<=intactdiff<=hi
     r=dict(mode=mode,year=y,family=family,notice=notice,metric=metric,a=t.names[i],b=t.names[j],intact=intactdiff,low=lo,high=hi,lowmask=p.ids(l),highmask=p.ids(h))
     if chain:r.update(actual=M[1,i]-M[1,j],changed=int(((M[1:,i]-M[1:,j])!=intactdiff).sum()),opposite=int(((M[1:,i]-M[1:,j])*intactdiff<0).sum()))
     else:r.update(actual='',changed='',opposite='')
     for k,m in [('l',l),('h',h)]:
      a=play(m)
      r.update({k+'Ha':a[notice][i],k+'Hb':a[notice][j],k+'Fa':a['F'][i],k+'Fb':a['F'][j]})
     results.append(r)
  print(mode,y,notice,len(results),flush=True)
if __name__=='__main__':
 fixed=[];histories=[];obs=[];results=[];ordinary=[]
 pred=[Path('preds/base.csv'),Path('preds/age.csv')]
 for t in tasks.kp(pred,joint=True):
  assert np.array_equal(t.events.st.d.p[:,4,6],t.events.st.d.p[:,4,7])
  compute(t,'age')
  compute(t,'primary',False)
 wr('age.csv',results);wr('age_intact.csv',fixed);wr('age_masks.csv',ordinary)
 results=[];fixed=[]
 ds=p.panels();q=tasks.joint_cut(ds[0])
 for orig,d in zip(tasks.kp(),ds[1:]):
  assert np.array_equal(orig.events.st.d.ids,d.ids)
  orig.events.st.d=d;orig.names=d.models
  t=rs.alerts(orig,q,0,False);compute(t,'standard')
 wr('roster.csv',results);wr('intact.csv',fixed);wr('masks.csv',histories);wr('shifted.csv',obs)
