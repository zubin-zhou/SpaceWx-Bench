"""Shared checks and helpers. All study outputs stay in the working directory."""
from pathlib import Path as P
import os, sys, json, hashlib, numpy as np
from types import SimpleNamespace as Obj
rep = P(os.environ['REP'])
sys.path[:0] = [str(rep), str(rep / 'analysis/primary')]
from wx_metrics import *
from spacewx.selection import ridge


def sha(f):
    return hashlib.sha256(P(f).read_bytes()).hexdigest()


def eq(a, b, atol=1e-10):
    np.testing.assert_allclose(a, b, atol=atol, rtol=0, equal_nan=True)


def holm(items, src='p', key='adjusted'):
    prev = 0.0
    for k, item in enumerate(sorted(items, key=lambda a: a[src])):
        prev = min(1.0, max(prev, (len(items) - k) * item[src]))
        item[key] = prev


def verify_clock(file):
    """Check the calendar and training inputs independently of ZIP compression."""
    with np.load(file) as z:
        data = b''.join((z[key].tobytes() for key in sorted(z.files)))
    if hashlib.sha256(data).hexdigest() != 'a4e40526c62002a33d25e884dc62758bc8b5ede8907c9b01150cf0f79602ae93':
        raise ValueError('Mismatched D7 calendar, inputs or split. Check the SpaceWx-Bench edition.')


def clockload():
    verify_clock('clock.npz')
    with np.load('hourly.npz') as data:
        if 'product' not in data or str(data['product'])!='P' or not np.array_equal(data['Q'][:,0], data['A'][:,0]):
            raise ValueError('Rebuild the historical study with registered provisional Dst.')
    return Obj(**dict(np.load('clock.npz')))


def writing(f, x):
    P(f).write_text(json.dumps(x, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf8')
out = P('results')
out.mkdir(exist_ok=True)


def write(name, data):
    save(out / (name + '.csv'), data)
seeds = (17, 43, 101)
