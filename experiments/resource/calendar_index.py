from pathlib import Path
import hashlib,csv,sys
from datetime import datetime
root=Path(sys.argv[1]);out=Path(sys.argv[2])
def read(f):
 with f.open(encoding='utf-8-sig') as s:return list(csv.DictReader(s))
def save(name,rows):
 with (out/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
panels=read(out/'development.csv')
registry=[];calls=[];seen=set()
for r in read(out/'manifest.csv'):
 key=r['task'];k='D7' if key=='KP' else key
 fold=r['fold'];path=root/key/fold/'test.csv'
 rows=read(path);sha=hashlib.sha256(path.read_bytes()).hexdigest()
 assert len(rows)==int(r['test']) and len(set(a['target_utc'] for a in rows))==int(r['test_targets'])
 reg=k in ('D1','D2','D3','D6')
 for a in rows:
  i,t,g=[a[x] for x in ('issue_utc','target_utc','group')]
  lag=(datetime.fromisoformat(t)-datetime.fromisoformat(i)).total_seconds()/3600
  assert lag>=0 and (k,fold,i,t,g) not in seen,(k,fold,i,t,g)
  seen.add((k,fold,i,t,g))
  calls.append(dict(task=k,fold=fold,issue_utc=i,target_utc=t,group=g,lead_h=round(lag,6)))
 p=[a for a in panels if a['task']==k]
 assert all(bool(a['bolt'])==reg and bool(a['chronos2'])==reg for a in p)
 registry.append(dict(task=k,key=key,fold=fold,source=['Wind','OMNI / Kyoto Dst','PSP / Solar Orbiter','SWPC / GFZ or DGD','SWPC / edited or science','daily radio report','native + SWPC / GFZ'][int(k[1])-1],target=['field','Dst','radial speed','Kp>=5','X1+','F10.7','Kp>=5'][int(k[1])-1],metric=p[0]['metric'],train=r['train'],validation=r['val'],calls=len(rows),targets=r['test_targets'],first_issue=min(a['issue_utc'] for a in rows),last_target=max(a['target_utc'] for a in rows),input=['field + plasma','Dst + plasma and field','speed','bulletin cycles and timing','bulletin cycles and timing','current + prior + forecast or reserve','native probability + bulletin + lead'][int(k[1])-1],zero_shot='Bolt-Tiny / Chronos-2' if reg else 'unscored: no calibrated event adapter',stress={'D7':'R1 paired leads','D5':'R3 entrant fit','D6':'R2 complete issues'}.get(k,'none'),test_sha256=sha))
assert len(registry)==13 and len(panels)==75
save('registry.csv',registry);save('schedule.csv',calls)
print(len(calls))
