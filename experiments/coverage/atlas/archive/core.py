from pathlib import Path
import os,sys,hashlib,json,csv,itertools,collections
from datetime import datetime,timedelta
E=Path(os.environ['EXPERIMENTS'])
sys.path.insert(0,str(E/'unified/matrix'))
import protocol as p
from protocol import np,tasks,ar,rs,kp_stress,Obj
def rd(f):
 with open(f,encoding='utf-8-sig',newline='') as stream:return list(csv.DictReader(stream))
def wr(f,data):
 with open(f,'w',encoding='utf8',newline='') as stream:
  w=csv.DictWriter(stream,fieldnames=list(data[0]),lineterminator='\n')
  w.writeheader();w.writerows(data)
def sha(f):return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def now(x):return datetime.fromisoformat(x.replace('Z','+00:00'))
if __name__=='__main__':
 print(p.flare.__file__,tasks.BANK)
 f=p.flare.source()['panels']
 for k,v in f.items():print(k,len(v),str(next(iter(v.items())))[:600])
 print(tasks.entrant.PANELS)
 for t in tasks.kp([Path('preds/base.csv'),Path('preds/age.csv')],joint=True):
  print(t.names,t.period,t.n,t.cuts,len(t.units),t.q[0][-2:])
  d=t.events.st.d;print(d.target[0],d.target[-1],t.events.names[:2],d.__dict__.keys())
