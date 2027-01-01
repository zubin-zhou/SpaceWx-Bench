from .physical import TASKS, prepare, evaluate, replay, joint, reproduce
from . import physical


def _loader():
    try:
        import spacewx_physical
    except ModuleNotFoundError as exc:
        if exc.name != 'spacewx_physical':
            raise
        raise ImportError('Install the data wheel from https://doi.org/10.5281/zenodo.25865498 with python -m pip install <wheel-file>') from exc
    return spacewx_physical


def iter_folds(task, *, calendar=None, suvi=False, assets=None, wheel=None):
    from ._runtime.spacewx import physical as runtime
    if wheel is None:
        wheel = calendar is None and assets is None and (task in ('D3','D4','D5') or suvi)
    if not isinstance(wheel,bool):
        raise ValueError('Use paper IDs only')
    if wheel:
        _loader()
    yield from runtime.iter_folds(task,calendar=calendar,suvi=suvi,assets=assets,wheel=wheel)


def load_dataset(task='D7', *, fold=None, **kwargs):
    if task in ('D3','D4','D5') and fold is None:
        raise ValueError('Specify fold or use iter_folds')
    for part in iter_folds(task,**kwargs):
        if fold is None or part.fold==str(fold):
            return part
    raise ValueError('Unknown fold')


def load_replay(task,*,inputs=False):
    result=_loader().load_replay(task,inputs=inputs)
    result['identity']={k:result['identity'][k] for k in ('task','scheme','key')}
    return result


open_task=load_dataset
run_forecast=evaluate
physical.open_task=open_task
physical.iter_folds=iter_folds
physical.load_replay=load_replay
