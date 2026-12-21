from core import *
import response,inputs
from collections import defaultdict
def stamp(t):return t.strftime('%Y-%m-%dT%H:%M:%SZ')
hr=lambda h:timedelta(hours=h)
early=rd(E/'decade/messages.csv')
wire=rd(E/'kp/wire.csv')
kp={r['target_utc']:int(r['kp_thirds']) for s in ['decade/data','kp/data','kp/data-2026'] for r in rd(E/(s+'/observations.csv'))}
flare={r['target_utc']:r['edited'] for s in ['decade','flare'] for r in rd(E/(s+'/data/days.csv'))}
clocks=json.loads((E/'flare/sources.json').read_bytes())
K=defaultdict(list);F=defaultdict(list)
for r in early+wire:
 if r['state']!='chosen':continue
 s=r['scheduled_utc'];avail=max(s,r['issued_utc'],r['wmo_utc'])
 for day in [1,2]:
  dt=now(s).replace(hour=0,minute=0)+hr(24*day)
  for j in range(8):
   K['IEM',stamp(dt+hr(3*j))].append((s,avail,r['member'],int(r[f'day{day}_h{3*j:02d}'])))
  if r.get('radio')=='ok':
   F['IEM',stamp(dt)].append((s,avail,r['member'],int(r['r3_day'+str(day)])))
for file in ['kp/data/updates.csv','kp/data-2026/updates.csv']:
 for r in rd(E/file):
  if not r['kp_thirds'] or not r['issued_utc']:continue
  if r['target_utc'][:4]=='2023' and not ('0'<r['modified_utc']<'2024-02-01'):continue
  s=r['scheduled_utc'];K['NOAA',r['target_utc']].append((s,max(s,r['issued_utc']),r['file'],int(r['kp_thirds'])))
for r in rd(E/'flare/forecasts.csv'):
 if r['state']!='ok' or not r['r3_pct']:continue
 if r['target_utc'][:4]=='2023' and not ('0'<r['archive_utc']<'2024-02-01'):continue
 s=r['scheduled_utc'];src='NOAA' if r['archive']=='ncei' else 'IEM'
 F[src,r['target_utc']].append((s,max(s,r['issued_utc'],r['archive_utc'] if src=='IEM' else s),r['message'],int(r['r3_pct'])))
panels=p.panels()
def panel(src,year,task):
 isK=task=='R1'
 start={2023:'01-03',2024:'02-04',2025:'02-03',2026:'01-03' if isK else '01-01'}.get(year,'01-01')
 a=now(f'{year}-{start}T00:00:00Z');b=now(f'{year}-09-30T00:00:00Z') if year==2026 else now(f'{year}-12-31T00:00:00Z')
 by=[];labels=[];times=[]
 for i in range(((b-a).days+1)*(8 if isK else 1)):
  target=a+hr(i*(3 if isK else 24));dt=stamp(target);times.append(dt)
  y=kp[dt] if isK else flare[dt]
  if year==2023 and not isK:
   if any(clocks.get((target-hr(d)).strftime('%Y%m%devents.txt'),{}).get('modified','9')>='2024-02-01' for d in [0,24]):y=''
  labels.append(int(y) if y!='' else -1)
  row=[]
  for h in ([24,48] if isK else [47.5,35.5,23.5]):
   deadline=stamp(target-hr(h)+hr(5/60 if not isK and src=='IEM' else 0))
   options=sorted([r for r in (K if isK else F)[src,dt] if r[1]<=deadline],reverse=True)
   assert len({r[0] for r in options})==len(options)<=4
   row.append(options)
  by.append(row)
 links=sorted(set((s,f) for row in by for ch in row for s,_,f,v in ch))
 ix={f:i for i,(s,f) in enumerate(links)};assert len(ix)==len(set(s for s,f in links))==len(links)
 cuts=[i for i in range(1,len(links)) if now(links[i][0])-now(links[i-1][0])!=hr(12)]
 n=len(times);m=len(by[0])
 ids=np.full((n,m,4),-1,int);values=np.full_like(ids,-1)
 for i,row in enumerate(by):
  for j,ch in enumerate(row):
   for k,(_,_,f,v) in enumerate(ch):
    ids[i,j,k]=ix[f];values[i,j,k]=v
 labs=np.array(labels)
 if src=='NOAA' and isK:
  d=panels[year-2024] if year!=2023 else inputs.view('fixed','train')
  assert list(d.target[:n])==times
  assert list(d.files)==list(ix),(year,len(ix),len(d.files),list(set(ix)^set(d.files))[:3])
  assert np.array_equal(d.ids,ids.transpose(1,0,2).reshape(2*n,4))
  assert np.array_equal(labs,d.kp[:n] if year!=2023 else inputs.historical_labels(d))
 if src=='NOAA' and not isK and year>=2024:
  ref=days['val' if year==2024 else str(year)]
  assert {d:int(l) for d,l in zip(times,labs) if l>=0}=={d:r['y'] for d,r in ref.items() if r['y']!=None}
  for i,dt in enumerate(times):
   if dt in ref:
    for j,(_,_,l,op) in enumerate(ref[dt]['rows']):
     assert [r[2] for r in by[i][j]]==[r[1] for r in l][::-1],(dt,j,l,by[i][j])
     if l:assert abs(op[0][1][0]*100-values[i,j,0])<1e-6
 t=tasks.finish('KP' if isK else 'D5',str(year),['all','reduced'],list(ix),[s for s,_ in links],cuts,[],None)
 return Obj(t=t,src=src,task=task,y=labs,ids=ids,v=values,dates=times,links=links)
days=p.flare.source()['panels']
def calib(d):
 X=d.v[:,:,0]
 if d.task=='R1':
  z=X[d.y<15];n=len(z);assert d.y.min()>=0
  order=np.sort(z,axis=0)[::-1]
  q=[r for r in order[:n//20+1] if (z>r).any(1).sum()<=n//20][-1]
 else:
  z=X[d.y==0];n=len(z)
  q=np.repeat(np.sort(z.max(1))[::-1][n//20],3)
 assert (z>q).any(1).sum()<=n//20
 print('calibrate',d.task,n,(z>q).any(1).sum(),q)
 return q
if __name__=='__main__':
 for task in ['R1','R2']:
  for year in [2023,2024,2025,2026,2013,2018]:
   d=panel('IEM' if year<2023 else 'NOAA',year,task)
   print(task,year,len(d.y),len(d.links),int((d.ids[:,:,0]>=0).sum()))
   if year==2023:calib(d)
