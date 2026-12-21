from kp_stress import *
import json
def back(t,units,runs):
 # Right-to-left raw unit table scan. Columns include both signed contrasts
 # and extrema of the services individually. Keep next file for run adjacency.
 R=runs if runs else 0
 lo=[[] for i in range(t.n)];live=[1<<i for i in range(t.n)]
 const=np.zeros(6,dtype='i8')
 for u in units:
  if not u.keys:
   const+=u.v[0];continue
  lo[u.keys[0]].append(u)
  for j in range(u.keys[0]+1,u.keys[-1]+1):
   live[j]|=sum(1<<k for k in u.keys if k>=j)
 def vector(a):return np.r_[a,-a,(a[:,None]-a[None,:]).flatten()]
 dp={0:np.full((R+1,t.cap+1,48),2**55,dtype='i8')};dp[0][0,0]=vector(const)
 for i in reversed(range(t.n)):
  tmp={}
  for prev,f in dp.items():
   for x in (0,1):
    new=prev|(x<<i);state=new&live[i]
    run=int(bool(R) and x and (i+1 in t.cuts or not ((prev>>(i+1))&1)))
    if state not in tmp:tmp[state]=np.full_like(f,2**55)
    v=f[:R+1-run,:t.cap+1-x]
    if lo[i]:
     a=sum(u.v[sum(((new>>k)&1)<<o for o,k in enumerate(u.keys))] for u in lo[i])
     v=v+vector(a)
    dest=tmp[state][run:,x:]
    np.minimum(dest,v,out=dest)
  dp=tmp
 return np.minimum.reduce(list(dp.values()))
def main():
 edges=read('kp1/pairs.csv')
 count=0
 for first in (False,True):
  for a,t in zip(kp(),kp(first=first)):
   year=t.period;rule='first' if first else 'any'
   r,k=(9,27) if year=='2025' else (4,5)
   neg=scoring(a,True)[1]
   for key in ['H','U']:
    units=objective(t.units,neg,t,key)
    for mxrun in [0,r]:
     arr=back(t,units,mxrun)
     for m in ([2,r] if mxrun else ['free']):
      for cap in [k,t.cap]:
       v=arr[:(m if mxrun else 0)+1,:cap+1].min((0,1))
       d=v[12:].reshape(6,6)
       sub=[x for x in edges if (x['year'],x['credit'],x['key'],x['set'],x['cap'],x['runs'])==(year,rule,key,'budget',str(cap),str(m))]
       assert len(sub)==15
       for x in sub:
        i,j=t.names.index(x['a']),t.names.index(x['b'])
        assert (int(x['low']),int(x['high']),int(x['separate_low']),int(x['separate_high']))==(d[i,j],-d[j,i],v[i]+v[6+j],-v[j]-v[6+i])
        count+=1
   print(rule,year,'checked',count,flush=True)
 assert count==720

if __name__=='__main__':main()
