"""Rebuild the V12 Frozen R1 wind-only control from pinned provider files."""
import argparse
import csv
import gzip
import hashlib
import json
import os
import sys
from pathlib import Path as P
from types import SimpleNamespace
import warnings

for key in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS'):
    os.environ[key] = '1'
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier

kit = P(__file__).resolve().parents[1]
sys.path[:0] = [str(kit/'analysis/warnings'), str(kit)]
os.environ['REP'] = str(kit)
import matched as m
import build
from entrant import queries
from wx_metrics import save

if not __debug__ or (np.__version__, sklearn.__version__) != ('2.2.6','1.7.2'):
    raise SystemExit('Use Python without -O, NumPy 2.2.6 and scikit-learn 1.7.2')
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--inputs', type=P, required=True)
parser.add_argument('--out', type=P, required=True)
args = parser.parse_args()
src = args.inputs
args.out.mkdir(parents=True, exist_ok=False)
params = kit/'analysis/history/data'
with (params/'input_manifest.csv').open(encoding='utf8') as f:
    manifest = list(csv.DictReader(f))
pins = {r['file']: r['sha'] for r in manifest}
settings = json.loads((params/'annual_model.json').read_bytes())

# Retain the public clock, Kp outlooks and labels. Ignore the packaged risk scores.
split = m.bridge.Controlled('KP').split
parts = [split.train, split.val, split.test]
stack = lambda key: np.concatenate([getattr(p,key) for p in parts])
clock = SimpleNamespace(issue=stack('issue'), target=stack('target'),
    h=stack('x')[:,2], b=stack('x')[:,1], code=np.repeat(np.arange(3),[len(p) for p in parts]),
    train=split.train.y, valid=split.val.y)
rows = [{k:r[k] for k in ('issue_utc','target_utc','bulletin_kp','id')} for r in queries()]
issue = clock.issue.astype('U13').astype('datetime64[h]')
target = clock.target.astype('U13').astype('datetime64[h]')
i = (issue - np.datetime64('2022-12-01T00')).astype(int)
assert i.min() >= 25
tables = {'p': [], 'm': []}
for r in manifest:
    fn = r['file']
    if not fn.endswith('.gz'):
        continue
    k, b, e = fn[0], fn[1:11], r['url'].split('time.max=')[1][:10]
    f = src / fn
    assert hashlib.sha256(gzip.decompress(f.read_bytes())).hexdigest() == pins[fn], fn
    a = pd.read_csv(f, header=None, na_values=['null', 'None', 'N/A'])
    ix = pd.to_datetime(a[0], utc=True).dt.tz_localize(None)
    assert ix.min() >= pd.Timestamp(b) and ix.max() < pd.Timestamp(e)
    x = a.loc[a.iloc[:, -2] == 1]
    x = x.loc[:, {'m': [3, 4], 'p': [2, 1]}[k]].copy()
    x.index = ix.loc[x.index]
    assert x.index.is_monotonic_increasing
    if k == 'p':
        x = x.mask(x < 0)
        x.loc[x[2] <= 0, 2] = np.nan
    if k == 'm':
        x = x.mask(x <= -999)
        x.loc[x[4] < 0, 4] = np.nan
    assert not np.isinf(x.values).any()
    nd = x.index.duplicated(keep=False)
    if nd.any():
        disagree = x.loc[nd].groupby(level=0).nunique(dropna=False).max(axis=1) > 1
        x = x.loc[~x.index.isin(disagree.index[disagree])]
        x = x.loc[~x.index.duplicated()]
    assert x.index.is_unique
    g = x.groupby(x.index.floor('h'))
    p = g.mean().where(g.count() >= 30)
    tables[k].append(p)

grid = pd.date_range('2022-12-01', '2026-10-01', freq='h', inclusive='left')
wind = pd.concat([pd.concat(tables[k]) for k in 'pm'],axis=1).reindex(grid).to_numpy(float)
assert wind.shape == (33600,4)
# Fit on the four solar-wind variables only. Column 38 supplies the Kp label.
parts = []
for y in range(2011, 2025):
    f = src / f'omni2_{y}.dat'
    assert hashlib.sha256(f.read_bytes()).hexdigest() == pins[f.name], y
    a = np.loadtxt(f, usecols=[24, 23, 16, 8, 38])
    x = a[:, :4]
    x[x == [9999, 999.9, 999.9, 999.9]] = np.nan
    parts.append(a)
data = np.vstack(parts)
start = np.datetime64('2011-01-01T00')
yr = issue.astype('datetime64[Y]').astype(int) + 1970
print(np.unique(yr, return_counts=True), wind.shape, i.min(), issue.min(), issue.max())
pred = np.full(len(issue), np.nan)
for y in (2023, 2024, 2025):
    stop = int((np.datetime64(f'{y - 1}-12-05T00') - start).astype(int))
    begin = int((np.datetime64(f'{y - 11}-01-01T00') - start).astype(int))
    for h in (24, 48):
        tr = np.arange(begin, stop - h - 4, 3)
        x = data[tr[:, None] - np.arange(2, 26), :4].transpose(0, 2, 1).copy().reshape(len(tr), 96)
        valid = np.isfinite(x).all(1)
        label = data[tr + h, 4]
        assert np.isfinite(label).all() and label.max() <= 90
        assert not np.isin(start + tr + h, target[clock.code == 2]).any()
        m0 = HistGradientBoostingClassifier(**settings).fit(x[valid], (label[valid] >= 50).astype(int))
        sel = (np.minimum(yr, 2025) == y) & (clock.h == h)
        assert start + stop < issue[sel].min()
        mat = wind[i[sel, None] - np.arange(2, 26)]
        pred[sel] = m0.predict_proba(mat.transpose(0, 2, 1).copy().reshape(sel.sum(), 96))[:, 1]
        print(y, h, valid.sum(), start + tr[-1] + h, sel.sum())
assert np.isfinite(pred).all()
x = wind[i[:, None] - np.arange(25, 1, -1)]
(speed, density, bz, bt) = x.transpose(2, 0, 1)
bs = np.maximum(-bz, 0)
ch = np.dstack([x, bs, bs * speed / 1000, density * (speed / 400) ** 2])
with warnings.catch_warnings():
    warnings.simplefilter('ignore', RuntimeWarning)
    history = np.column_stack([ch[:,-1], np.nanmean(ch[:,-6:],1), np.nanmean(ch,1),
        np.nanmin(ch,1), np.nanmax(ch,1), np.isnan(ch).mean(1)])
assert history.shape == (20792,42)
fit,_ = build.fit(clock, pred, history, rows)
np.savez_compressed(args.out/'fit.npz', **fit)
# Use the common panel indices only. All service scores and fallback come from this fit.
reference,_,_,_,panels,_ = m.load(omni=True)
for k in ['index','thirds']:
    np.testing.assert_array_equal(reference[k], fit[k])
assert list(fit['ids'].astype(str)) == [s[5:] for s in reference['ids'].astype(str)]
results = m.evaluate(fit, panels, {k:fit[k] for k in m.MODELS}, [2,4,0], 'Bulletin', fit['fallback'])
for k, records in zip(('policy','limits','events','paired'), results):
    save(args.out/(k+'.csv'), records)
print('R1 without Dst', [(r['model'],r['H'],r['F']) for r in results[0] if r['year']=='all'])
