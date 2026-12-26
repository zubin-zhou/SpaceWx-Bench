import csv,sys,collections
from pathlib import Path
w=Path(sys.argv[1])
def read(f):
 with f.open() as h:return list(csv.DictReader(h))
rows=read(w/'schedule.csv')
for k,t,d in [('D7','T1','T1'),('D5','T2','T2'),('D6','T3','demo/data')]:
 def key(r):return (r['issue_utc'],r['target_utc'],r.get('group','header/'+r.get('cycle','') if t=='T2' else r.get('lead_h')))
 q=collections.Counter(map(key,read(w/d/'test.csv')))
 sub=[a for a in rows if a['task']==k]
 assert set(q)<=set(map(key,sub)),list(set(q)-set(map(key,sub)))[:2]
 print(t,len(q),sum(q.values()),len({a[1] for a in q}),collections.Counter(q.values()))
 for a in sub:
  a.update(view={"T1":"R1", "T2":"R3", "T3":"R2"}[t],test_options=q[key(a)])
with (w/'bridge.csv').open('w',newline='') as f:
 v=csv.DictWriter(f,fieldnames=list(rows[-1]));v.writeheader();v.writerows(a for a in rows if 'view' in a)
import json,hashlib
files={}
for t,d in [('T1','T1'),('T2','T2'),('T3','demo/data')]:
 m=json.loads((w/d/'manifest.json').read_text())
 for f,v in m['sha256'].items():assert hashlib.sha256((w/d/f).read_bytes()).hexdigest()==v
 files[t]={a['file'] for f in (w/d).glob('files-*.csv') for a in read(f)}
 print(t,len(files[t]))
print('shared',len(files['T1']&files['T2']))
s=collections.Counter(a['target_utc'] for a in rows if a['task']=='D7')
assert sum(v for v in s.values() if v==2)==9648
assert sum(a['test_options']>0 and s[a['target_utc']]!=2 for a in rows if a['task']=='D7')==0
d6=read(w/'tables/D6/fixed/test.csv')
assert sum(a['current_valid']=='False' for a,b in zip(d6,[b for b in rows if b['task']=='D6']) if not b['test_options'])==63
