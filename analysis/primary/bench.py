"""SpaceWx-Bench | one prediction per scheduled call, or full option-level replay."""
import argparse, csv, hashlib, io, json, math, os, subprocess, sys
from pathlib import Path

ALL=[f'D{i}' for i in range(1,8)]
LOCAL=ALL[:3]
BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "experiments/certify"))
from replay_ids import REPLAYS, HELP
R = list(REPLAYS)
DEFAULT = BASE if (BASE / "spacewx/core.py").is_file() else Path(os.environ.get("SPACEWX_REPO", "."))
def digest(f): return hashlib.sha256(f.read_bytes()).hexdigest()
FIELDS=['call_id','panel','issue_utc','target_utc','prediction']
def ident(panel,k):
    return json.dumps([panel,*k.values()],ensure_ascii=True,separators=(',',':'))
def row(panel,k):
    return [ident(panel,k),panel,k.get('issue_utc',k.get('decision_utc','')),k['target_utc']]
def example_csv(folder):
    """Make a ready-to-score file from the upstream dated predictions."""
    with (folder/'calls.csv').open('x',encoding='utf8',newline='') as out:
        w=csv.writer(out)
        w.writerow(FIELDS)
        for path in sorted((folder/'predictions').glob('*.csv')):
            with path.open(encoding='utf-8-sig',newline='') as src:
                for v in csv.DictReader(src):
                    value=v.pop('prediction')
                    w.writerow(row(path.stem,v)+[value])
def require(ok,message):
    if not ok: raise ValueError(message)

def calendar(t,base):
    if t not in LOCAL: return None
    require(base,f'{t} needs --calendars PATH with a prepared {t} subdirectory. See inputs.')
    c=base.resolve()/t
    for fn in ['folds/folds.json','checked.json','dst-grid/baselines/grid.csv' if t=='D2' else 'input-grid']:
        require((c/fn).exists(),f'Incomplete {t} calendar, missing {fn}. Prepare again from verified raw files.')
    require(json.loads((c/'checked.json').read_bytes()).get('status')=='passed',f'{t} calendar checks did not pass')
    return c

def schedule(ds,core):
    if ds.task in core.SCALAR:
        for fold,stream in ds.folds():
            for r in stream:
                yield fold.task,dict(issue_utc=str(r.issue_utc),target_utc=str(r.target_utc))
    else:
        for r in core.read(ds.task,'test'):
            yield ds.task,{k:r[k] for k in core.KEYS[ds.task]}

def report_primary(folder):
    # Load the copy next to this adapter even if the checkout contributes other scripts.
    import importlib.util
    here=Path(__file__).resolve().parent
    spec=importlib.util.spec_from_file_location('primary_scores',here/'primary.py')
    api=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api)
    records=api.evaluate(folder/'scores.csv',api.read(here/'../frozen/panels.csv'))
    with (folder/'primary.csv').open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]),lineterminator='\n')
        w.writeheader();w.writerows(records)
    print('Primary scores:',folder/'primary.csv')

def diagnostics(root,t,ds,folder,keys,values,validation=None,thresholds=None):
    import numpy as np
    sys.path.insert(0,str(root/'experiments/controls'))
    from entry_review import perform
    perform(t,ds,folder,keys,np.array(values),validation,thresholds)

def table(a,root):
    from spacewx import core
    from analysis.tools import adapter as start
    t=a.task
    ds=core.load_dataset('KP' if t=='D7' else t,calendar(t,a.calendars))
    keys=list(schedule(ds,core))
    code=[ident(panel,k) for panel,k in keys]
    require(len(set(code))==len(code)>0,'Invalid schedule')
    require(not a.out.exists(),'Choose a fresh output path')
    fields=FIELDS
    if a.command=='template':
        a.out.parent.mkdir(parents=True,exist_ok=True)
        with a.out.open('x',encoding='utf8',newline='') as h:
            w=csv.writer(h); w.writerow(fields)
            w.writerows(row(panel,k)+[''] for panel,k in keys)
        print(t,len(keys),'calls. Fill prediction only. Do not edit IDs or timestamps.')
        return
    if a.validation and t not in ('D5','D7'):raise ValueError('Validation forecasts apply only to D5 or D7')
    if a.thresholds and (t!='D7' or not all(0<=v<=1 for v in a.thresholds)):raise ValueError('Supply two D7 probabilities')
    if a.validation:
        sys.path.insert(0,str(root/'experiments/controls'))
        from entry_review import validate_keys,folds
        a.validation=validate_keys(t,folds(t,ds)[0].val,using=a.validation)
    blob=a.csv.read_bytes()
    data=csv.reader(io.StringIO(blob.decode('utf-8-sig')),strict=True)
    require(next(data,None)==fields,'Use the template header from bench.py template')
    index={ident(p,k):row(p,k) for p,k in keys}
    values={}
    for i,line in enumerate(data,2):
        require(len(line)==5 and index.get(line[0])==line[:-1],f'Unknown call or changed fields at line {i}')
        require(line[0] not in values,f'Duplicate call at line {i}')
        try: y=float(line[-1])
        except ValueError: raise ValueError(f'Missing or non-numeric prediction at line {i}')
        require(math.isfinite(y),f'Non-finite prediction at line {i}')
        if t in ['D4','D5','D7']: require(0<=y<=1,f'Probability outside [0,1] at line {i}')
        if t=='D6': require(y>=0,f'Negative flux at line {i}')
        values[line[0]]=y
    require(len(values)==len(code),f'Missing {len(code)-len(values)} calls. Every scheduled call is required.')
    a.out.mkdir(parents=True)
    from tempfile import TemporaryDirectory
    with TemporaryDirectory(dir=a.out) as tmp:
        for panel in sorted({p for p,k in keys}):
            core.write(Path(tmp)/(panel+'.csv'),[dict(**k,prediction=values[ident(p,k)]) for p,k in keys if p==panel])
        ds.evaluate(Path(tmp),a.out/'scores')
    results=list(start.results(t,a.out))
    core.write(a.out/'scores.csv',results)
    report_primary(a.out)
    diagnostics(root,t,ds,a.out,keys,[values[k] for k in code],a.validation,a.thresholds)
    meta=dict(task=t,scheduled=len(code),sha256=hashlib.sha256(blob).hexdigest(),note=a.note,
              evaluator=digest(root/'spacewx/core.py'),calendar=digest(ds.calendar/'checked.json') if t in LOCAL else None)
    (a.out/'receipt.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf8')
    print(t,len(code),'calls scored in',len(results),'panels. See',a.out/'scores.csv')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo',type=Path,default=DEFAULT,help='Defaults to the containing checkout, then SPACEWX_REPO or cwd')
    subs=parser.add_subparsers(dest='command',required=True)
    for cmd,helptext in [('template','Create a CSV without labels'),('score','Score a filled CSV on the original calendar')]:
        p=subs.add_parser(cmd,help=helptext)
        p.add_argument('task',choices=ALL);p.add_argument('--calendars',type=Path)
        p.add_argument('--out',type=Path,required=True)
        if cmd=='score':
            p.add_argument('--csv',type=Path,required=True)
            p.add_argument('--note',default='')
            g=p.add_mutually_exclusive_group()
            g.add_argument('--validation',type=Path,help='Own D5/D7 predictions on validation-template keys')
            g.add_argument('--thresholds',type=float,nargs=2,metavar=('Q24','Q48'),help='Externally frozen D7 thresholds')
    p=subs.add_parser('validation-template',help='D5/D7 key template to calibrate your alert policy')
    p.add_argument('task',choices=['D5','D7'])
    p.add_argument('--out',type=Path,required=True)
    for cmd in ['inputs','prepare','example','replay']:
        p=subs.add_parser(cmd,help={'example':'Fit and score a development adapter','replay':'Score every eligible forecast option on the shared outage schedules',
                 'inputs':'List pinned source requirements or check a local folder offline','prepare':'Verify local files and build calendars, with optional explicit fetch'}[cmd])
        choices=R if cmd=='replay' else ALL if cmd=='example' else LOCAL
        p.add_argument('--tasks',nargs='+',choices=choices,help=HELP if cmd=='replay' else None,default=['D7'] if cmd=='example' else ['R1'] if cmd=='replay' else LOCAL)
        if cmd in ('example','replay'):
            p.add_argument('--model',type=Path,help='Trusted Python adapter')
            p.add_argument('--note',default='')
        if cmd=='example':p.add_argument('--calendars',type=Path)
        if cmd in ('inputs','prepare'):
            p.add_argument('--sources',type=Path)
            p.add_argument('--audit',type=Path,help='Save per-file expected and observed digests and recovery details as JSON, even on mismatch.')
        if cmd=='prepare':p.add_argument('--fetch',action='store_true',help='Contact providers and reuse verified files when present')
        if cmd!='inputs':p.add_argument('--out',required=True,type=Path)
    a=parser.parse_args()
    root=a.repo.resolve()
    require(all((root/f).is_file() for f in ['analysis/tools/benchmark.py','analysis/tools/adapter.py','spacewx/core.py']),'Use --repo PATH before the command, or set SPACEWX_REPO to the full checkout.')
    sys.path.insert(0,str(root))
    os.environ.update(PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    if a.command=='validation-template':
        sys.path.insert(0,str(root/'experiments/controls'))
        from entry_review import validate_keys
        from controlled import Controlled
        return validate_keys(a.task,Controlled('KP' if a.task=='D7' else a.task).split.val,output=a.out)
    if a.command in ('template','score'): return table(a,root)
    require(len(set(a.tasks))==len(a.tasks),'Repeated task')
    def call(file,*args,quiet=False):
        return subprocess.run([sys.executable,'-B',str(root/file),*map(str,args)],cwd=root,
                              capture_output=quiet,check=not quiet)
    if a.command in ('inputs','prepare'):
        raw=a.sources.resolve() if a.sources else None
        if a.audit:require(not a.audit.exists(),'Choose a fresh --audit path.')
        fetch_failed=False
        if a.command=='prepare':
            require(raw or a.fetch,'Give --sources PATH. Enable --fetch only to download missing inputs.')
            out=a.out.resolve()
            require(not out.exists(),'Choose a fresh output folder.')
            if a.fetch:
                folder=out.parent/(out.name+'-source')
                require(not folder.exists(),'Choose a fresh path for the source cache.')
                try:
                    call('analysis/tools/benchmark.py','fetch','--tasks',*a.tasks,'--out',folder,*(['--reuse',raw] if raw else []))
                except subprocess.CalledProcessError:
                    fetch_failed=True
                    print('Retrieval incomplete. Keep the source folder and use it with --sources on the next attempt.',file=sys.stderr)
                raw=folder
        if a.audit:
            sys.path.insert(0,str(root/'experiments/development'))
            from check_inputs import report
            inventory=[report(t,raw/t if raw else None) for t in a.tasks]
            a.audit.parent.mkdir(parents=True,exist_ok=True)
            with a.audit.open('x',encoding='utf8') as h:
                json.dump(dict(protocol="D1-D3",tasks=inventory,
                    recovery="Use the original edition and corresponding receipt. Reuse verified files with prepare --sources CACHE --fetch --out NEW. A different edition cannot stand in for a missing one."),
                    h,ensure_ascii=False,indent=2)
            print('Edition report',a.audit)
        require(not fetch_failed,'Fetch failed. See the retrieval log and the source audit before retrying.')
        opts=[z for t in a.tasks for z in ['--'+t.lower(),raw/t]] if raw else []
        check=call('analysis/tools/benchmark.py','inputs','--tasks',*a.tasks,*opts,'--json',quiet=True)
        if not check.stdout:raise ValueError(check.stderr.decode('utf8',errors='replace')[-400:])
        records=json.loads(check.stdout)
        require({r['task'] for r in records}==set(a.tasks),'Incomplete inventory')
        for r in records:
            print(r['task'],r['total'],'required',r['counts'],('matched' if r['matched'] else 'incomplete') if raw else 'inventory only')
            if raw:
                for miss in r['unresolved'][:3]:print(' ',miss['file'],miss['status'])
                for err in r['errors'][:2]:print(' ',err)
        if not raw:
            print('Inspect local copies with inputs --sources RAW. Downloads require prepare --fetch.')
            return
        require(not check.returncode and all(r['matched'] for r in records),'Inputs incomplete. Recheck editions or use prepare --sources RAW --fetch --out NEW. Offline D4-D7 and R1-R3 remain available.')
        if a.command=='prepare':
            call('analysis/tools/benchmark.py','inputs','--tasks',*a.tasks,*opts,'--local-only','--prepare',out)
            for t in a.tasks:calendar(t,out)
            print('Use --calendars',out)
        return
    if a.command == "replay":
        for t in a.tasks:
            item = REPLAYS[t]
            print(f"{t} <- {item.forecast} {item.target} ({item.protocol})", flush=True)
    cmd=['--tasks',*a.tasks,'--out',a.out.resolve(),'--note',a.note]
    if a.command=='example':
        for t in a.tasks:calendar(t,a.calendars)
        if a.calendars:cmd+=['--calendars',a.calendars.resolve()]
    if a.model:cmd+=['--model',a.model.resolve()]
    call('analysis/tools/adapter.py',*cmd)
    if a.command=='example':
        report_primary(a.out)
        from spacewx import core
        for t in a.tasks:
            folder=a.out/t
            example_csv(folder)
            ds=core.load_dataset('KP' if t=='D7' else t,calendar(t,a.calendars))
            keys=list(schedule(ds,core))
            with (folder/'calls.csv').open(encoding='utf8',newline='') as h:
                values={r['call_id']:float(r['prediction']) for r in csv.DictReader(h)}
            with (folder/'primary.csv').open('x',encoding='utf8',newline='') as h:
                with (a.out/'primary.csv').open(encoding='utf8',newline='') as f:
                    src=csv.DictReader(f)
                    w=csv.DictWriter(h,fieldnames=src.fieldnames)
                    w.writeheader()
                    w.writerows(z for z in src if z['task']==t)
            diagnostics(root,t,ds,folder,keys,[values[ident(p,k)] for p,k in keys])
        print('Ready-to-score calls.csv files are inside the task folders. Keep predictions private.')
    for t in a.tasks:require((a.out/t/('report/summary.csv' if t in R else 'selection.json')).is_file(),'Missing task result '+t)
    info=dict(adapter=digest(Path(__file__).resolve()),runner=digest(root/'analysis/tools/adapter.py'),cli=digest(root/'analysis/tools/benchmark.py'),
              evaluator=digest(root/'spacewx/core.py'),scores=digest(a.out/'scores.csv'))
    (a.out/'version.json').write_text(json.dumps(info,indent=2)+'\n',encoding='utf8')

if __name__=='__main__':
    try: main()
    except (OSError,ValueError,KeyError,ImportError,csv.Error,subprocess.CalledProcessError) as err:
        print('Could not complete operation.',err,file=sys.stderr)
        sys.exit(2)
