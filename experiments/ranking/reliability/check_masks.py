from kp_stress import *
import collections
def run():
 z=read('kp1/rotations.csv'); pairs=read('kp1/pairs.csv')
 nn=0
 for first in (False,True):
  for t in kp(first=first):
   mode='first' if first else 'any'
   ev=t.events;d=ev.st.d;wk=ar.outcomes(ar.panel(ar.BANK,'fixed-year'+t.period[-2:]+'-wmo'))
   original=np.where(~np.isin(d.slots,wk.slots))[0]
   times=np.array([np.datetime64(x[:16]) for x in d.slots])
   on=np.array([np.datetime64(x[:16]) for x,y in zip(ev.names,ev.peak) if y>=21])
   diff=(on[:,None]-times[None,:])/np.timedelta64(1,'h')
   shock=np.where(((diff>24)&(diff<=48)).any(0))[0]
   def minutes(ids):return np.asarray((times[ids]-times[0])/np.timedelta64(1,'m'),int)
   def seg(v):return sorted(map(len,np.split(v,np.where(np.diff(v)>720)[0]+1)))
   for typ,m in [('archive',original),('strong',shock)]:
    base=minutes(m)
    index=minutes(np.arange(t.n))
    masks=collections.defaultdict(dict)
    for x in z:
     if (x['credit'],x['year'],x['family'])!=(mode,t.period,typ):continue
     off=int(x['offset']);masks[off][x['model']]=x
     obs=np.array([int(a) for a in x['ids'].split()],int)
     if off<0:assert not len(obs)
     else:assert np.array_equal(minutes(obs),np.sort((base+1440*off)%((index[-1]//1440+1)*1440))) and seg(minutes(obs))==seg(base)
    for off in range(index[-1]//1440+1):
     b=np.sort((base+1440*off)%((index[-1]//1440+1)*1440))
     assert (off in masks)==(np.isin(b,index).all() and seg(b)==seg(base))
    for key in ['H','U']:
     a=np.array([[int(members[n][key]) for n in t.names] for members in masks.values()])
     for row in pairs:
      if (row['year'],row['credit'],row['set'],row['key'])!=(t.period,mode,typ,key):continue
      i,j=t.names.index(row['a']),t.names.index(row['b'])
      assert [int(row[k]) for k in ['low','high','separate_low','separate_high']]==[(a[:,i]-a[:,j]).min(),(a[:,i]-a[:,j]).max(),a[:,i].min()-a[:,j].max(),a[:,i].max()-a[:,j].min()]
      nn+=1
    if typ=='strong':
     drop=ev.replay(())
     lost=ev.replay(tuple(m))
     print(mode,t.period,'Kp>=7 losses', {n:[str(x) for x,p in zip(ev.names,ev.peak) if p>=21 and x in drop[n]['leads'] and x not in lost[n]['leads']] for n in t.names})
 print('fixed shape intervals',nn,'model rows',len(z));assert nn==240
if __name__=='__main__':run()
