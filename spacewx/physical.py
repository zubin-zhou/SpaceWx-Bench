"""Evaluate forecasts and service replays using the paper task IDs."""
import argparse
import csv
import hashlib
import json
import re
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from ._runtime.spacewx import registry

REPAIR = "Use a complete checkout of the evaluation repository."

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(__file__).resolve().with_name('_runtime')
_TASKS = {t.physical:t for t in registry.TASKS.values()}
TASKS = {k:t.key for k,t in _TASKS.items()}
MAP = {t.legacy:t.physical for t in _TASKS.values()}
MAP['KP'] = 'D7'
TOKEN = re.compile(r'(?<![A-Za-z0-9])(D[1-7]|R[123]|KP)(?![a-zA-Z0-9+])')
EXAMPLE = ROOT/'examples/physical.py'


def names(s):
    return TOKEN.sub(lambda m: MAP[m[0]], s).replace('r1_no_dst','D7-R_no_dst')


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write(p, obj):
    p.write_text(json.dumps(obj, indent=2),encoding='utf8')


def convert(src, dst):
    """Only migrate one generation. Never translate hashes or numerical fields."""
    dst.parent.mkdir(parents=True,exist_ok=True)
    if dst.exists():
        raise ValueError('Duplicate output: '+str(dst))
    text = src.read_bytes().decode('utf8')
    if src.suffix == '.csv':
        header = next(csv.reader(text.splitlines()[:1]))
        if 'report' in src.parts and 'task' in header and src.parent.parent.name in ('R1','R2','R3'):
            t=MAP[src.parent.parent.name]
            text=re.sub(r'(?m)^(?:KP|D[1-7])(?=,)',t,text)
        elif set(header).intersection({'task','service','task_metric','forecast','dataset'}):
            text = names(text)
    else:
        text = names(text)
        if src.suffix=='.json' and src.parent.name in ('data','report','replay') and src.parent.parent.name in ('R1','R2','R3'):
            data=json.loads(text)
            if 'task' in data:
                data['task']=MAP[src.parent.parent.name]
                text=json.dumps(data,ensure_ascii=False)
    if src.suffix=='.json' and src.parent.name=='scores':
        for label,code in [('wind-field-grid','D3'),('dst-grid','D5'),('psp-to-solo-grid','D4'),('solo-to-psp-grid','D4')]:
            text=re.sub(r'"task":\s*"'+label+'"','"task": "'+code+'", "target_grid": "'+label+'"',text)
    dst.write_bytes(text.encode())


def materialize(raw, out, codes):
    for f in raw.rglob('*'):
        if not f.is_file() or f.name in ('physical.json','physical.csv') or f.suffix=='.log':
            continue
        rel=f.relative_to(raw)
        target=out/names(rel.as_posix())
        if f.suffix in ('.json','.csv','.svg','.txt'):
            convert(f,target)
        else:
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(f,target)
    warning_log=raw/'warnings.log'
    if warning_log.exists():
        brier=warning_log.read_text(encoding='utf8').splitlines()[-3:]
        if 'Brier loss' not in brier[0]:
            raise ValueError('Missing Brier results')
        (out/'warnings/brier.txt').write_text(chr(10).join(brier)+chr(10),encoding='utf8')
    version=out/'version.json'
    if version.exists() and (out/'scores.csv').exists():
        fields=json.loads(version.read_bytes())
        if 'scores' in fields:
            fields['frozen_scores_sha256']=fields['scores']
            fields['scores']=sha(out/'scores.csv')
            write(version,fields)
    for code in codes:
        verified=out/code/'replay/verified.json'
        if verified.exists():
            payload=json.loads(verified.read_bytes())
            if 'report' in payload:
                payload['frozen_report']=payload.pop('report')
            payload['files_sha256']={x.name:sha(x) for x in (out/code/'report').glob('*') if x.is_file()}
            write(verified,payload)
    meta={'scheme':'physical','tasks':[{'task':k,'key':_TASKS[k].key} for k in codes]}
    if (raw/'physical.json').exists():
        old=json.loads((raw/'physical.json').read_bytes())
        for k in ('model_sha256','kp_archive_sha256'):
            if k in old:
                meta[k]=old[k]
    summary=raw/'physical.csv'
    if summary.exists():
        with summary.open(encoding='utf-8-sig',newline='') as stream:
            rows=csv.DictReader(stream)
            with (out/'physical.csv').open('w',encoding='utf8',newline='') as dest:
                w=csv.DictWriter(dest,[k for k in rows.fieldnames if k!='source_id'],extrasaction='ignore')
                w.writeheader()
                w.writerows(rows)
    seal=out/'predictions/seal.json'
    if seal.exists():
        payload=json.loads(seal.read_bytes())
        payload['files']={f.name:sha(f) for f in seal.parent.glob('*.csv')}
        write(seal,payload)
        meta['seal_sha256']=sha(seal)
    for k in codes:
        entry=out/k/'report/entry.csv'
        if entry.exists():
            meta.setdefault('entries',{})[k]=sha(entry)
    write(out/'physical.json',meta)


def verify(folder,code):
    m=json.loads((folder/'physical.json').read_bytes())
    if m['scheme']!='physical' or {'task':code,'key':_TASKS[code].key} not in m['tasks']:
        raise ValueError('Wrong task or numbering scheme')
    return m


def run(cmd,out,codes,args=(),*,submission=None,storm=None,flare=None):
    if cmd in ('replay','joint'):
        required=['value/workflow.py','certify/run.py','warnings/cost/robust.py',
                  'fair/comparison.py','choice/src/common.py','episodes/outages.py','linked/shared.py']
        if 'D1-R' in codes:
            required.extend('unified/stability/aligned/'+name+'.csv' for name in ('ridge','boost','mlp'))
        for name in required:
            if not (ENGINE/'experiments'/name).is_file():
                raise FileNotFoundError('Missing evaluation input: '+name+'. '+REPAIR)
    out=Path(out).resolve()
    if out.exists():
        raise ValueError('Choose a new output directory')
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        tmp=Path(temp)
        raw=tmp/'run'
        argv=(['-m','spacewx.reproduction'] if cmd=='reproduce' else
              ['-c','import sys; from spacewx.physical import main; main(sys.argv[1:])',cmd])
        argv.extend(map(str,args))
        if submission:
            src=Path(submission).resolve()
            code=codes[0]
            seal=src/'seal.json'
            if verify(src.parent,code).get('seal_sha256')!=sha(seal):
                raise ValueError('Prediction seal changed')
            data=json.loads(seal.read_bytes())
            if data['task']!=code or data['files']!={p.name:sha(p) for p in src.glob('*.csv')}:
                raise ValueError('Wrong or altered predictions')
            folder=tmp/'input'
            folder.mkdir()
            old='KP' if code=='D7' else _TASKS[code].legacy
            data['task']=old
            files={}
            for f in src.glob('*.csv'):
                dest=folder/((old+'.csv') if f.name==code+'.csv' else f.name)
                b=f.read_bytes()
                if b.startswith(b'task,'):
                    b=b.replace(b'\n'+code.encode()+b',',b'\n'+old.encode()+b',')
                dest.write_bytes(b)
                files[dest.name]=sha(dest)
            data['files']=files
            write(folder/'seal.json',data)
            argv.extend(['--submission',str(folder),'--legacy-submission'])
        if cmd=='joint':
            for k,path,flag in zip(codes,(storm,flare),('--storm','--flare'),strict=True):
                folder=Path(path).resolve()
                meta=verify(folder,k)
                entry=folder/k/'report/entry.csv'
                if meta['entries'][k]!=sha(entry):
                    raise ValueError('Changed predictions for '+k)
                dest=tmp/k
                report=dest/_TASKS[k].legacy/'report'
                report.mkdir(parents=True)
                shutil.copyfile(entry,report/'entry.csv')
                write(report/'witnesses.json',{'inputs':[sha(entry)]})
                write(dest/'physical.json',dict(registry_sha256=sha(ENGINE/'spacewx/tasks.json'),
                                               tasks=[_TASKS[k].stamp('physical')]))
                argv.extend([flag,str(dest)])
        proc=subprocess.run([sys.executable,'-B',*argv,'--out',str(raw)],
                            cwd=ROOT if cmd=='reproduce' else ENGINE,env=dict(os.environ,OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",OMP_NUM_THREADS="1",PYTHONUTF8="1"),capture_output=True,encoding='utf8',errors='replace')
        if proc.returncode:
            logs=sorted(raw.glob('*.log'))
            details=[line for log in logs for line in log.read_text(encoding='utf8',errors='replace').splitlines()
                     if 'Error:' in line or ': error:' in line or 'No such file' in line]
            if details:
                raise ValueError(names(details[0])+' Check your adapter and checkout. '+REPAIR)
            raise ValueError(names(proc.stderr[-1800:]))
        dest=tmp/'release'
        dest.mkdir()
        materialize(raw,dest,codes)
        if submission:
            m=json.loads((dest/'physical.json').read_bytes())
            m['seal_sha256']=sha(seal)
            write(dest/'physical.json',m)
        report=dest/'scores/report.json'
        if report.exists():
            meta=json.loads(report.read_bytes())
            if meta.get('task')!=codes[0]:
                raise ValueError('Unexpected score task')
            file=(src if submission else dest/'predictions')/(codes[0]+'.csv')
            if file.exists() and 'sha256' in meta:
                meta['frozen_sha256']=meta['sha256']
                meta['sha256']=sha(file)
                write(report,meta)
        if cmd=='reproduce':
            if (dest/'frozen').exists():
                from .bounds import bounds, rankings
                rankings(dest/"frozen/roster")
                bounds(dest/'frozen/D7-R_no_dst/endpoints.json')
            if (dest/'audit').exists():
                from .bounds import audit_pairs
                audit_pairs(dest/'audit')
            receipt=dest/'run.json'
            receipt.write_bytes(receipt.read_bytes().replace(str(raw).encode(),str(out).encode()).replace(
                json.dumps(str(raw))[1:-1].encode(),json.dumps(str(out))[1:-1].encode()))
        if cmd=='reproduce':
            print('Reproduced:', ', '.join(json.loads(receipt.read_bytes())['studies']))
        dest.rename(out)
    for p in ('physical.csv','joint.csv','scores','run.json'):
        if (out/p).exists():
            return out/p
    return out


def evaluate(code,out,*,model=None,submission=None,calendar=None,suvi=False,assets=None):
    registry.resolve(code,scheme='physical',kind='forecast')
    args=[code]
    for flag,path in [('--model',model),('--calendar',calendar),('--assets',assets)]:
        if path is not None:
            args.extend([flag,Path(path).resolve()])
    if suvi:
        args.append('--suvi')
    if submission and model:
        raise ValueError('Choose either predictions or a model')
    return run('evaluate',out,[code],args,submission=submission)


def replay(code,out,*,model=EXAMPLE):
    codes=['D7-R','D1-R'] if code=='both' else [code]
    for k in codes:
        registry.resolve(k,scheme='physical',kind='replay')
    return run('replay',out,codes,[code,'--model',Path(model).resolve()])


def joint(out,*,storm,flare,year=2025,missing=None):
    args=['--year',year]
    if missing:
        args.extend(['--missing',*missing])
    return run('joint',out,['D7-R','D1-R'],args,storm=storm,flare=flare)


def reproduce(study,out,full=False):
    if study not in ('all','audit','frozen','warnings'):
        raise ValueError('Unknown study')
    return run('reproduce',out,[],[study]+(['--full'] if full else []))

def hf_config(code):
    return registry.translate_config(code,source='physical',target='physical')


def main(argv):
    p = argparse.ArgumentParser(prog='python -m spacewx',description=__doc__)
    sub = p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('list')
    build=sub.add_parser('prepare')
    build.add_argument('code',choices=['D3','D4','D5'])
    build.add_argument('--source',type=Path)
    build.add_argument('--out',type=Path,required=True)
    sub.add_parser('reproduce',help='See python -m spacewx reproduce --help')
    e = sub.add_parser('evaluate')
    e.add_argument('code',choices=[k for k,t in _TASKS.items() if not t.parent])
    e.add_argument('--submission',type=Path)
    e.add_argument('--calendar',type=Path)
    e.add_argument('--assets',type=Path)
    e.add_argument('--suvi',action='store_true')

    e.add_argument('--model',type=Path)
    w = sub.add_parser('replay')
    w.add_argument('code',choices=[k for k,t in _TASKS.items() if t.parent]+['both'])
    w.add_argument('--model',type=Path,default=EXAMPLE)
    j = sub.add_parser('joint')
    for k in ('storm','flare'):
        j.add_argument('--'+k,type=Path,required=True)
    j.add_argument('--missing',nargs='+')
    j.add_argument('--year',type=int,default=2025)
    for command in (e,w,j):
        command.add_argument('--out',type=Path,required=True)
    opts = vars(p.parse_args(argv))
    cmd = opts.pop('cmd')
    if cmd == 'list':
        for t in _TASKS.values():
            print(t.physical,t.key)
        return
    try:
        print(dict(evaluate=evaluate,replay=replay,joint=joint,prepare=prepare)[cmd](**opts))
    except (ValueError,KeyError,ImportError,OSError,subprocess.CalledProcessError) as err:
        p.error(str(err))



def prepare(code,out,*,source=None):
    if code not in ('D3','D4','D5'):
        raise ValueError('Only D3, D4 and D5 need local calendar preparation')
    call = ("import sys; from pathlib import Path; from spacewx.core import prepare; "
            "prepare(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None)")
    cmd = [sys.executable, '-B', '-c', call, _TASKS[code].legacy, str(Path(out).resolve())]
    if source:
        cmd.append(str(Path(source).resolve()))
    result=subprocess.run(cmd,cwd=ENGINE,capture_output=True,encoding='utf8',errors='replace')
    if result.returncode:
        errors = [line for line in result.stderr.splitlines()
                  if 'Error:' in line and not line.startswith('subprocess.CalledProcessError')]
        detail = errors[0] if errors else ''.join(result.stderr.strip().splitlines()[-1:])
        raise ValueError(f'Cannot prepare {code}: {detail or result.returncode}')
    return Path(out)
