from pathlib import Path as P
import csv,json,os,sys,subprocess
w=P.cwd()
if P('options').exists() or P('outage.json').exists():
 raise FileExistsError('Start in an empty work directory')
ex=P(sys.argv[1]).resolve()/'experiments'
os.chdir(w)
if not P('options').exists():
 subprocess.run([sys.executable,'-B',ex/'certify/options/export.py','options'],check=True)
sys.path.insert(0,str(ex/'reliability'))
from evaluate import panels,np,comparison,read
import tasks
v,d,d2=panels()
q=tasks.joint_cut(v,5)
print(d.models,d.t,d.n,q.shape,d.ids.shape,d.p.shape,d.target[0],d.slots[0])
names=['linear','patch','tab','multi']
ix=[d.models.index(x) for x in names]
files=[a for a in read(ex/'unified/matrix/out/files.csv') if a['task']=='KP' and a['period']=='2025']
assert len(files)==d.n==662
groups=comparison.episodes(d.y[:d.t],0)
assert len(groups)==64
result=dict(names=names,files=[r['file'] for r in files],gaps=list(map(int,np.flatnonzero(d.cuts))),events=[])
for g in groups:
 a=[]
 for j in g:
  for offset,h in enumerate([24,48]):
   if h-3*(j-g[0])<12:continue
   k=j+offset*d.t
   cand=[]
   for pos,file_id in enumerate(list(d.ids[k])+[-1]):
    if file_id<0 and pos<4:continue
    flags=(d.p[k,pos]>q[offset])[ix]
    cand.append([int(file_id),*map(int,flags)])
   a.append([int(h-3*(j-g[0])),cand])
 result['events'].append([str(d.target[g[0]]),a])
grid=read(ex/'unified/stability/out/grid.csv')
method=read(ex/'unified/stability/out/methods.csv')
result['cases']=[]
for a,b in [('linear','patch'),('tab','multi')]:
 j,=[r for r in grid if (r['year'],r['group'],r['credit'],r['runs'],r['cost'],r['a'],r['b'])==('2025','3','any','4','0',a,b)]
 m,=[r for r in method if (r['period'],r['task'],r['metric'],r['runs'],r['a'],r['b'])==('2025','KP','H','4',a,b)]
 result['cases'].append(dict(pair=[a,b],low=int(j['low']),high=int(j['high']),greedy=int(m['greedy_low']),basic=int(m['basic_low']),exact_ids=list(map(int,j['min_ids'].split())),greedy_ids=list(map(int,m['greedy_min'].split()))))
(w/'outage.json').write_text(json.dumps(result,separators=(',',':')))
