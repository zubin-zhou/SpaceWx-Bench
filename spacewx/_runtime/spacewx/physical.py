"""Paper IDs at the boundary, unmodified v1.4.1 records inside the scorers."""
import argparse
import csv
import hashlib
import json
import runpy
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from . import registry as ids
from . import unified
from .forecast import run_forecast
from .warning import run_warning
from .joint import run_joint

ROOT = Path(__file__).resolve().parents[1]
TASKS = {t.physical: t for t in ids.TASKS.values()}
EXAMPLE = ROOT / 'examples/physical.py'


def _task(code, kind):
    return ids.resolve(code, scheme='physical', kind=kind)


def hf_config(code, *, legacy=False):
    return ids.translate_config(code, source='physical', target='legacy' if legacy else 'physical')


def _wheel(mode):
    if mode == 'legacy':
        import spacewx_bench
        return spacewx_bench
    if mode is not True:
        raise ValueError("Choose True or 'legacy' for wheel")
    import spacewx_physical
    for code, t in TASKS.items():
        if spacewx_physical.TASKS[code].stamp('physical') != t.stamp('physical'):
            raise ValueError('Wheel registry mismatch')
    return spacewx_physical


class View:
    """Read-only naming overlay. The original object remains available as raw."""
    def __init__(self, obj, task):
        if obj.task != task.legacy:
            raise ValueError('Unexpected source task')
        self.raw = obj
        self.task = task.physical

    def __getattr__(self, key):
        if key.startswith('_') or key == 'export':
            raise AttributeError(key)
        obj = getattr(self.raw, key)
        if key in ('train','val','test'):
            return View(obj, TASKS[self.task])
        return obj

    def __len__(self):
        return len(self.raw)

    def __getitem__(self, index):
        item = self.raw[index]
        return dict(item, task=self.task) if 'task' in item else item

    def audit(self):
        result = self.raw.audit()
        if 'task' in result:
            result.update(task=self.task, scheme='physical')
        return result

    def index_rows(self):
        for row in self.raw.index_rows():
            yield dict(row, task=self.task, scheme='physical')

    def modality_rows(self):
        for row in self.raw.modality_rows():
            yield dict(row, task=self.task, scheme='physical')

    def write_index(self, path, *, modalities=False):
        unified.IndexedPartition.write_index(self, path, modalities=modalities)


def iter_folds(code, *, calendar=None, suvi=False, assets=None, wheel=False):
    t = _task(code, 'forecast')
    if suvi and code not in ('D1','D2'):
        raise ValueError('SUVI is available for D1 and D2')
    if wheel:
        if assets is not None:
            raise ValueError('The wheel manages its own image assets')
        loader = _wheel(wheel)
        if wheel is True:
            yield from loader.iter_folds(code, calendar=calendar, suvi=suvi)
            return
        folds = loader.iter_folds(t.legacy, calendar=calendar, suvi=suvi)
    else:
        folds = unified.iter_folds(t.legacy, calendar=calendar, assets=assets,
                                   modalities=('base','suvi') if suvi else ('base',))
    for fold in folds:
        yield View(fold, t)


def open_task(code, *, fold=None, **options):
    t = _task(code, 'forecast')
    if fold is None and t.key in ('wind_field','wind_speed','dst'):
        raise ValueError('Specify fold or use iter_folds')
    for part in iter_folds(code, **options):
        if fold is None or part.fold == str(fold):
            return part
    raise ValueError('Unknown fold for ' + code)


def load_replay(code, *, inputs=False, wheel=True):
    t = _task(code, 'replay')
    if inputs and code != 'D7-R':
        raise ValueError('Only D7-R accepts inputs=True')
    loader = _wheel(wheel)
    if wheel is True:
        return loader.load_replay(code, inputs=inputs)
    return dict(task=code, identity=t.stamp('physical'),
                raw=loader.load_replay(t.legacy, inputs=inputs))


def _sha(file):
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()


def _summary(out, source, tasks):
    """Keep the archived score files untouched and translate only identity fields."""
    with source.open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        raw = row.pop('task', None) or row.pop('service', None)
        if raw:
            t = ids.resolve('D7' if raw == 'KP' else raw, scheme='legacy')
            if t not in tasks:
                raise ValueError('Unexpected result task')
            row.update(task=t.physical, source_id=raw)
        else:
            raise ValueError('Missing task column')
    path = Path(out)/'physical.csv'
    with path.open('x', newline='', encoding='utf8') as stream:
        columns = ['task','source_id'] + [k for k in rows[0] if k not in ('task','source_id')]
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _record(out, tasks, model=None, **extra):
    info = dict(tasks=[t.stamp('physical') for t in tasks],
                registry_sha256=_sha(ROOT/'spacewx/tasks.json'), **extra)
    if model:
        info['model_sha256'] = _sha(model)
    with (Path(out)/'physical.json').open('x') as stream:
        json.dump(info, stream, indent=2)


def _require(folder, t):
    info = json.loads((Path(folder)/'physical.json').read_bytes())
    if info['registry_sha256'] != _sha(ROOT/'spacewx/tasks.json') or t not in [
            ids.check_stamp(x) for x in info['tasks']]:
        raise ValueError('Incompatible task or registry')
    return info


def _wrap(factory, t):
    def train(batch):
        model = factory(View(batch, t))
        return lambda data: model(View(data, t))
    return train


def evaluate(code, out, *, model=None, submission=None, calendar=None,
             suvi=False, assets=None, legacy_submission=False):
    t = _task(code, 'forecast')
    if suvi and code not in ('D1','D2'):
        raise ValueError('SUVI is available for D1 and D2')
    if model and submission:
        raise ValueError('Use a model or predictions')
    if legacy_submission and not submission:
        raise ValueError('Specify a legacy submission')
    models = None
    if model:
        candidates = runpy.run_path(str(model))['candidates'](code)
        models = {name:_wrap(factory,t) for name,factory in candidates.items()}
    if submission:
        folder = Path(submission).resolve()
        if not legacy_submission or (folder.parent/'physical.json').exists():
            receipt = _require(folder.parent,t)
            if receipt.get('seal_sha256') != _sha(folder/'seal.json'):
                raise ValueError('Prediction seal changed')
        seal = json.loads((folder/'seal.json').read_bytes())
        if seal['task'] != ('KP' if t.legacy=='D7' else t.legacy):
            raise ValueError('Wrong prediction task')
    result = run_forecast(t.legacy, out, models=models, submission=submission,
                          calendar=calendar, suvi=suvi, assets=assets)
    pred = Path(submission) if submission else Path(out)/'predictions'
    extra = dict(seal_sha256=_sha(pred/'seal.json'))
    if t.key == 'storm_risk':
        extra['kp_archive_sha256'] = _sha(ROOT/'spacewx/data/KP.zip')
    _record(out,[t],model,**extra)
    if (result/'scores.csv').exists():
        return _summary(out, result/'scores.csv', [t])
    return result


@contextmanager
def _adapter(model):
    # The frozen runner imports a file in a subprocess. Translate only its entry ID.
    with TemporaryDirectory() as folder:
        path = Path(folder)/'adapter.py'
        mapping = {t.legacy:t.physical for t in TASKS.values() if t.parent}
        path.write_text("import runpy\nuser = runpy.run_path(" + repr(str(Path(model).resolve()))
                        + ")['fit']\ndef fit(task, train, validation):\n    return user("
                        + repr(mapping) + "[task], train, validation)\n", encoding='utf8')
        yield path


def replay(code, out, *, model=EXAMPLE):
    tasks = [_task(k,'replay') for k in (('D7-R','D1-R') if code=='both' else (code,))]
    out = Path(out).resolve()
    if out.exists() or not Path(model).is_file():
        raise ValueError('Choose an existing adapter and a fresh output path')
    with _adapter(model) as adapter:
        if tasks[0].parent == 'radio_flux':
            subprocess.run([sys.executable,'-B','wxbench.py','replay','--tasks',tasks[0].legacy,
                            '--model',str(adapter),'--out',str(out)],cwd=ROOT,check=True)
            source = out/'scores.csv'
        else:
            source = run_warning('both' if code=='both' else tasks[0].legacy,out,model=adapter)
    _record(out,tasks,model)
    return _summary(out,source,tasks)


def joint(out, *, storm, flare, missing=None, year=2025):
    tasks = [_task(k,'replay') for k in ('D7-R','D1-R')]
    for folder,t in zip((storm,flare),tasks):
        _require(folder,t)
    result = run_joint(out,storm=storm,flare=flare,missing=missing,year=year)
    _record(out,tasks, sources={t.physical: _sha(Path(path)/'physical.json')
                                 for path,t in zip((storm,flare),tasks)})
    return result

def main(argv):
    p = argparse.ArgumentParser(prog='python -m spacewx physical',description=__doc__)
    sub = p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('list')
    e = sub.add_parser('evaluate')
    e.add_argument('code',choices=[k for k,t in TASKS.items() if not t.parent])
    e.add_argument('--submission',type=Path)
    e.add_argument('--calendar',type=Path)
    e.add_argument('--assets',type=Path)
    e.add_argument('--suvi',action='store_true')
    e.add_argument('--legacy-submission',action='store_true')
    e.add_argument('--model',type=Path)
    w = sub.add_parser('replay')
    w.add_argument('code',choices=[k for k,t in TASKS.items() if t.parent]+['both'])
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
        for t in TASKS.values():
            print(t.physical,t.key,'(legacy '+t.legacy+')')
        return
    try:
        print(dict(evaluate=evaluate,replay=replay,joint=joint)[cmd](**opts))
    except (ValueError,KeyError,ImportError,OSError,subprocess.CalledProcessError) as err:
        p.error(str(err))
