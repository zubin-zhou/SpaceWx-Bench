from pathlib import Path
import sys,os,subprocess as sp,csv,json,zipfile,hashlib,shutil
from time import perf_counter
rep=Path(os.environ['REP'])
kit=rep/'kits/SpaceWx-Bench-Compare.zip'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def rows(f):return list(csv.DictReader(f.open()))
assert sha(kit)=='d326e420f0ab448f9bcaad13b977c165f4301819c64e91ee89f46f6bff6c6ebd'
home=Path(sys.argv[1]);home.mkdir()
with zipfile.ZipFile(kit) as z:z.extractall(home)
for line in (home/'SHA256SUMS').read_text().splitlines():
 digest,f=line.split(maxsplit=1);assert sha(home/f)==digest
shutil.copyfile('start.py',home/'start.py')
shutil.copyfile(home/'experiments/value/entry.py',home/'example.py')
logs={}
def command(name,expected,*args):
 tic=perf_counter()
 r=sp.run([sys.executable,'-B','start.py',*args],cwd=home,text=True,capture_output=True)
 logs[name]=dict(code=r.returncode,seconds=round(perf_counter()-tic,3))
 (home/(name+'.txt')).write_text(r.stdout+r.stderr)
 print(name,r.returncode,logs[name]['seconds'],flush=True)
 assert r.returncode==expected,(r.stdout,r.stderr)
command('check',0,'--inspect')
command('default',0,'--out','quick')
command('existing',2,'--out','quick')
command('all',0,'--tasks','D4','D5','D6','D7','R1','R2','R3','--model','example.py','--note','Published adapter, no external data','--out','trial')
command('blocked',2,'--tasks','D1','D2','D3','D7','--out','partial')
command('mismatch',2,'--tasks','D2','--sources','missing','--out','wrong')
assert json.loads((home/'partial/run.json').read_bytes())['results']['D7']['status']=='scored'
assert not (home/'wrong/D2').exists()
summary=rows(home/'trial/scores.csv')
for r in summary:
 t=r['task']
 if t.startswith('R'):
  data=rows(home/'trial'/t/'report/summary.csv')
  x,=[v for v in data if r['panel'].split('/')[0]==v['period'] and r['metric']==v['metric']]
  sign=1 if x['a']=='entry' else -1
  assert [float(r[k]) for k in ['low','high']]==sorted([sign*float(x[k]) for k in ['low','high']])
  assert float(r['low'])<=float(r['score'])<=float(r['high'])
 if t in ['D7','R1']:assert r in rows(home/'quick/scores.csv')
logs['totals']=dict(rows=len(summary),tasks=len(set(r['task'] for r in summary)),kit=sha(kit),launcher=sha(Path('start.py')))
Path('community.json').write_text(json.dumps(logs,indent=2))
shutil.copyfile(home/'trial/scores.csv','offline_scores.csv')
