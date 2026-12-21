from pathlib import Path
import csv,sys,json,hashlib,re,collections
import numpy as np
from datetime import datetime
root=Path(sys.argv[1]); ex=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ex/'certify'))
from interface import splits
def read(f):
 with open(f,encoding='utf-8-sig') as stream:return list(csv.DictReader(stream))
tr,q=[read('options/'+s+'_options.csv') for s in ['train','query']]
_,q0,labels=splits('KP')
assert [r['id'] for r in q]==[r['id'] for r in q0]
def sha(x):return hashlib.sha256(x).hexdigest()
files={}
for fname,folder in [('sources.json','kp_raw'),('data-2026/updates.json','late_raw')]:
 for f,h in json.loads((ex/'kp'/fname).read_bytes())['files'].items():
  files.setdefault(f,[]).append((root/folder/f,h))
data=tr+q
ids=sorted(set(r['file_id'] for r in data)); text={};checked={}
for f in ids:
 for p,h in files.get(f,[]):
  if p.exists() and sha(p.read_bytes())==h:break
 else:raise RuntimeError(f)
 checked[f]=h
 s=p.read_bytes().decode('latin1')
 m=re.search(r'Rationale\s*:(.*?)(?:\n\s*B\.|\Z)',s,flags=re.I|re.S)
 text[f]=re.findall('[a-z]+|[0-9]+',(m[1].lower() if m else ''))[:96]
counts=collections.Counter(t for f in sorted({r['file_id'] for r in tr}) for t in text[f])
vocab={w:i+2 for i,(w,n) in enumerate(counts.most_common(1022)) if n>=2}
tok=np.zeros((len(data),96),'i4');x=[];y=[];weight=[];group=[];clock=[]
seen=set()
for i,r in enumerate(data):
 words=text[r['file_id']]
 tok[i,:len(words)]=[vocab.get(t,1) for t in words]
 u=datetime.fromisoformat(r['issue_utc']);h=int(r['lead_h']);a=float(r['age_h'])
 assert u>=max(datetime.fromisoformat(r[k]) for k in ('scheduled_utc','printed_utc')) and a>=0
 assert (datetime.fromisoformat(r['target_utc'])-u).total_seconds()==3600*h
 k=(u,h);primary=k not in seen;seen.add(k)
 clock.append(int((u-datetime.fromisoformat('2022-01-01T00:00:00Z')).total_seconds()/3600))
 p=np.clip(float(r['native']),1e-6,1-1e-6)
 x.append([np.log(p/(1-p)),float(r['bulletin_kp']),a,h])
 part=r.get('split','train')
 group.append(0 if part=='train' else (1 if part=='validation' and primary else 2))
 y.append(int(r['y']) if part=='train' else int(labels[r['target_utc']]) if part=='validation' and primary else -1)
 weight.append(float(r.get('sample_weight',1)))
assert sum(np.array(group)==1)==3489 and min(np.array(y)[np.array(group)==1])>=0
Path('ingress').mkdir(exist_ok=True)
np.savez_compressed('ingress/rows.npz',x=x,tok=tok,clock=clock,y=y,group=group,w=weight)
meta=dict(text_files=len(checked),empty=sum(not t for t in text.values()),vocab=len(vocab),sha=sha(Path('ingress/rows.npz').read_bytes()),groups=collections.Counter(group),years=json.loads((ex/'refresh/years.json').read_bytes()))
print({k:v for k,v in meta.items() if k!='years'})
Path('ingress/meta.json').write_text(json.dumps(meta))
Path('text_hashes.json').write_text(json.dumps(checked,indent=1))
Path('vocab.json').write_text(json.dumps(vocab,indent=1))
