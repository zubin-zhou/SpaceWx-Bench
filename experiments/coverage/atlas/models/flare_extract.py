from flux import *
sys.path.insert(0,str(E/'certify'))
import interface,flare
import json
r,queries,_=interface.splits('D5')
assert len(r)==1062
idx=json.loads((E/'flare/sources.json').read_bytes())
cut='2024-02-01'
def known(day):
 return all(idx.get(plus(day[:10],j).replace('-','')+'events.txt',{}).get('modified','9')<cut for j in [0,-1])
r=[z for z in r if known(z['target_utc'])];assert max(z['issue_utc'] for z in r)<cut
from collections import defaultdict
s={(z['target_utc'],int(z['cycle'])):z for z in rows(E/'flare/forecasts.csv') if z['archive']=='ncei'}
for z in r:
 for j in range(4):
  if z['value_'+str(j)]!='':
   m=s[z['target_utc'],j]
   assert '0'<m['archive_utc']<cut and max(m['issued_utc'],m['scheduled_utc'])<=z['issue_utc']
data=flare.source();X=[];labels=[];days=[];official=[];fallback=[]
for k in ['val','2025','2026']:
 for d,day in data['panels'][k].items():
  if day['y'] is None:continue
  assert d>cut
  days.append(d[:10]);labels.append(day['y'])
  for c,t,l,o in day['rows']:
   vals,probs=o[0]
   X.append(vals+[c,0]);official.append(probs[0]);fallback.append(not l)
a=np.array([[z['value_'+str(j)] if z['value_'+str(j)]!='' else np.nan for j in range(4)]+[z['cycle'],0] for z in r],float)
y=np.array([int(z['y']) for z in r])
assert len(days)==916 and len(X)==3*len(days)
np.savez('private/flare.npz',x=a,y=y,query=np.array(X,float),official=official,empty=fallback,dates=days)
np.save('private/truth.npy',np.array(labels))
print('train',len(y),sum(y),'test days',len(days))
