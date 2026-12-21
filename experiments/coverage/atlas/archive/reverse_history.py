from core import *
import reverse,history
checks=[]
saved=rd('history_bounds.csv')
def audit(t,h,f,tag):
 for key,units in [('H',h),('F',f)]:
  v=reverse.back(t,units,2,t.cap).min((0,1))
  for which,l,b in [('all',v[0],-v[2]),('gain',v[5],-v[6])]:
   for side,value in [('low',l),('high',b)]:
    r,=[s for s in saved if s['comparison']==which and s['metric']==key and s['end']==side and all(s[k]==x for k,x in tag.items())]
    assert int(r['result'])==value,(r,value)
    checks.append(dict(**tag,metric=key,comparison=which,end=side,value=value))
history.verifier=audit
def verify_csv(name,data):
 assert [{k:str(v) for k,v in r.items()} for r in data]==rd(name),name
history.wr=verify_csv
import windows
assert len(checks)==len(saved)
wr('history_reverse.csv',checks)
print('independent reverse endpoints',len(checks))
