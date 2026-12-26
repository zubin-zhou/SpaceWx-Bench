"""SpaceWx-Bench companion: run several tasks with one adapter and a single result index."""
import argparse,csv,hashlib,json,sys,subprocess,os,platform,importlib.util
from pathlib import Path
from importlib.metadata import version, PackageNotFoundError

ROOT=Path(__file__).resolve().parents[2]
PIN='4b9856e0a91f6d23711921f4787c62bc46aa8aa7'
PRIVATE=['D1','D2','D3']
FREE=['D4','D5','D6','D7','R1','R2','R3']
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(1048576),b''):h.update(block)
 return h.hexdigest()
def load(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def results(task,folder):
 def row(panel,metric,score='',n='',low='',high='',file=''):
  return dict(task=task,panel=panel,metric=metric,score=score,verified=n,low=low,high=high,file=file)
 if task in PRIVATE:
  files=sorted((folder/'scores').glob('*.json'))
  if len(files)!=(2 if task=='D3' else 1):raise ValueError('missing calendar score')
  for f in files:
   a=json.loads(f.read_bytes())['calendar_summary']
   yield row(f.stem,'policy_RMSE_'+a['unit'],a['policy_rmse_a'],a['verified'],file='scores/'+f.name)
 elif task.startswith('D'):
  for r in load(folder/'scores/scores.csv'):
   key=next(x for x in ['mae','brier'] if x in r)
   yield row('/'.join(r[x] for x in ['period','clock','cycle','lead_h','labels'] if x in r),key,r[key],r['verified'],file='scores/scores.csv')
 else:
  for r in load(folder/'report/summary.csv'):
   if 'entry' not in [r['a'],r['b']]:raise ValueError('no entry in comparison')
   sign=1 if r['a']=='entry' else -1
   a,b=sorted([sign*float(r[k]) for k in ['low','high']])
   ref=r['b'] if sign==1 else r['a']
   yield row(r['period']+'/vs-'+ref,r['metric'],sign*float(r['intact']),low=a,high=b,file='report/summary.csv')

def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--repo',type=Path,default=ROOT)
 ap.add_argument('--tasks',nargs='+',choices=PRIVATE+FREE,help='R1 storms, R2 radio flux, R3 flare days',default=['D7','R1'])
 ap.add_argument('--out',type=Path)
 ap.add_argument('--model',type=Path,help='Trusted local adapter defining candidates and/or fit')
 ap.add_argument('--note',default='',help='Training data, dates, preprocessing and model provenance')
 ap.add_argument('--inspect',action='store_true',help='No model execution, downloads or output folder')
 ap.add_argument('--calendars',type=Path,help='Prepared calendar parent with D1/D2/D3 subfolders')
 ap.add_argument('--sources',type=Path,help='Local inputs in task subfolders')
 ap.add_argument('--fetch',action='store_true',help='Explicitly retrieve missing pinned provider inputs into a new folder')
 args=ap.parse_args()
 if len(set(args.tasks))!=len(args.tasks):ap.error('duplicate task')
 if args.inspect and args.fetch:ap.error('inspection never downloads')
 root=args.repo.resolve();cli=root/'analysis/tools/benchmark.py'
 if not cli.is_file():cli=root/'benchmark.py'
 if not cli.is_file():ap.error('use --repo with a full checkout or unpack the complete kit')
 adapter=(args.model or root/'experiments/value/entry.py').resolve()
 if not adapter.is_file():ap.error('missing model adapter')
 env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
 def call(*a):
  return subprocess.run([sys.executable,'-B',str(cli),*map(str,a)],cwd=root,env=env,capture_output=True,text=True,encoding='utf8',errors='replace')
 try:npver=version('numpy')
 except PackageNotFoundError:npver=None
 info=dict(companion_for=PIN,python=platform.python_version(),numpy=npver,adapter=digest(adapter),cli=digest(cli),training_note=args.note,results={})
 if not args.inspect:
  if not args.out:ap.error('set --out to a new directory')
  out=args.out.resolve()
  if out.exists():ap.error('output exists. Choose a new directory.')
  out.mkdir(parents=True)
 entries=[];ok=True
 for t in args.tasks:
  rec=info['results'][t]={}
  try:
   extra=[]
   if t in PRIVATE:
    prepared=args.calendars.resolve()/t if args.calendars else None
    raw=args.sources.resolve()/t if args.sources else None
    query=['inputs','--tasks',t,'--json']
    if raw:query.extend(['--'+t.lower(),raw])
    report=call(*query);a=json.loads(report.stdout)[0]
    rec.update(expected=a['total'],counts=a['counts'],matched=a['matched'])
    if not args.inspect:
     (out/(t+'-inputs.json')).write_text(report.stdout,encoding='utf8')
    if raw and not a['matched'] and not args.fetch:raise ValueError('edition mismatch or missing files. Inspect the input report. No substitutions made.')
    if not (root/'experiments/support/reproduce/run_calendar.py').is_file():
     raise ValueError('needs the full checkout via --repo. Offline tasks remain available.')
    if not prepared:
     if not raw and not args.fetch:raise ValueError('supply --sources, --calendars or explicitly enable --fetch')
     missing=[k for k in ['numpy','sklearn','scipy','pandas','xarray'] if not importlib.util.find_spec(k)]
     if missing:raise ValueError('install the full scalar environment per docs/START.md: '+', '.join(missing))
     if not args.inspect:
      if args.fetch and not a['matched']:
       dest=out/('fetch-'+t)
       fetch=call('fetch','--tasks',t,'--out',dest,*(['--reuse',args.sources.resolve()] if raw else []))
       (out/(t+'-fetch.log')).write_text(fetch.stdout+fetch.stderr,encoding='utf8')
       if fetch.returncode:raise ValueError('provider access incomplete. See fetch log and audit.csv')
       raw=dest/t
      prep=out/('prepared-'+t)
      cmd=call('inputs','--tasks',t,'--'+t.lower(),raw,'--local-only','--prepare',prep)
      (out/(t+'-prepare.log')).write_text(cmd.stdout+cmd.stderr,encoding='utf8')
      if cmd.returncode:raise ValueError('calendar build failed. See preparation log')
      prepared=prep/t
    if prepared:
     for f in ['folds/folds.json','checked.json']:
      if not (prepared/f).is_file():raise ValueError('incomplete calendar, missing '+f)
     rec['folds_sha256']=digest(prepared/'folds/folds.json')
     rec['check_sha256']=digest(prepared/'checked.json')
     extra=['--calendar',prepared]
   if not npver:raise ValueError('install numpy==2.2.6 for the evaluation commands')
   if not args.inspect:
    folder=out/t
    r=call('enter',t,'--model',adapter,'--out',folder,*extra)
    (out/(t+'.log')).write_text(r.stdout+r.stderr,encoding='utf8')
    if r.returncode:raise ValueError('entry failed. See '+t+'.log')
    values=list(results(t,folder))
    if not values:raise ValueError('empty scores')
    entries.extend(values);rec['rows']=len(values)
   rec['status']='ready' if args.inspect else 'scored'
  except (OSError,KeyError,ValueError,IndexError,TypeError,StopIteration) as e:
   ok=False;rec.update(status='blocked',reason=str(e))
  print(t,json.dumps(rec,ensure_ascii=False),flush=True)
 if not args.inspect:
  (out/'run.json').write_text(json.dumps(info,indent=2,ensure_ascii=False),encoding='utf8')
  if entries:
   with (out/'scores.csv').open('x',newline='',encoding='utf8') as f:
    w=csv.DictWriter(f,fieldnames=entries[0].keys(),lineterminator='\n')
    w.writeheader();w.writerows(entries)
   print('scores.csv: smaller D losses are better. Positive R margins favor your entry.')
   for row in entries:
    if row['task'].startswith('R'):
     print(row['task'],row['panel'],row['metric'],'intact',row['score'],'range',[row['low'],row['high']])
   if any(row['task'].startswith('R') for row in entries):
    print('Endpoint file lists are in each R task folder under report/witnesses.json.')
 return 0 if ok else 2
if __name__=='__main__':sys.exit(main())
