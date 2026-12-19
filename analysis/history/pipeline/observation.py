"""Reconstruct hourly inputs and apply the annual Kp classifiers on identical issues."""
import os, sys, json, gzip, hashlib, csv
from pathlib import Path as P
import numpy as np, pandas as pd, sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from common_rich import verify_clock


def sha(b):
    return hashlib.sha256(b).hexdigest()
manifest = list(csv.DictReader(open('input_manifest.csv', encoding='utf8')))
sources = {r['file'][0]: r['product'] for r in manifest if r['file'].endswith('.gz')}


def jobs():
    for r in manifest:
        name = r['file']
        if name.endswith('.gz'):
            yield (name[0], name[1:11], r['url'].split('time.max=')[1][:10], r['url'])
assert __debug__ and (np.__version__, sklearn.__version__) == ('2.2.6', '1.7.2')
pins = {r['file'][6:10]: r['sha'] for r in manifest if r['product'] == 'OMNI2'}
pins['params'] = json.loads(P('annual_model.json').read_bytes())
verify_clock('clock.npz')


def save(name, rows):
    with open(name + '.csv', 'w', newline='') as h:
        w = csv.DictWriter(h, list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
pub = P('input_manifest.csv')
locked = {r['file']: r for r in csv.DictReader(pub.open())} if pub.exists() else {}
clock = np.load('clock.npz')
orig = pref = earlier = P(sys.argv[1])
parts = []
meta = []
rt = []
start = np.datetime64('2011-01-01T00', 'h')
t0 = np.datetime64('2022-12-01T00', 'h')


def td(t):
    return int((np.datetime64(t, 'h') - start).astype(int))
for y in range(2011, 2027):
    f = orig / ('omni2_%d.dat' % y) if y < 2026 else pref / 'omni2_2026_Jan-Sep.dat'
    dig = sha(f.read_bytes())
    assert dig == pins[str(y)], (y, dig)
    cols = [0, 1, 2, 40, 24, 23, 16, 8] + ([38] if y < 2026 else [])
    a = np.loadtxt(f, usecols=cols)
    if y == 2026:
        a = np.c_[a, np.full(len(a), np.nan)]
    i = np.arange(len(a))
    assert np.all(a[:, :3] == np.c_[i * 0 + y, i // 24 + 1, i % 24]) and len(a) == td(f'{y + 1}-01-01' if y < 2026 else '2026-10-01') - td(f'{y}-01-01')
    x = a[:, 3:8]
    x[x == [99999, 9999, 999.9, 999.9, 999.9]] = np.nan
    assert np.isfinite(x[:, 0]).all()
    parts.append(a[:, 3:])
    meta.append(dict(file=f.name, product='OMNI2', url='https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/omni2_%d.dat' % y, sha=dig, bytes=f.stat().st_size, rows=len(a)))
all_a = np.vstack(parts)
A = all_a[td(t0):, :5]
tables = {k: [] for k in 'dmp'}
for k, b, e, u in jobs():
    fn = k + b + '.gz'
    f = earlier / fn
    z = gzip.decompress(f.read_bytes())
    dig = sha(z)
    assert dig == locked[fn]['sha']
    a = pd.read_csv(f, header=None, na_values=['null', 'None', 'N/A'])
    meta.append(dict(file=fn, product=sources[k], url=u, sha=dig, bytes=len(z), rows=len(a)))
    ix = pd.to_datetime(a[0], utc=True).dt.tz_localize(None)
    assert ix.min() >= pd.Timestamp(b) and ix.max() < pd.Timestamp(e)
    x = a if k == 'd' else a.loc[a.iloc[:, -2] == 1]
    prov = 'Kyoto' if k == 'd' else ' '.join(sorted(set(x.iloc[:, -1].dropna().astype(str))))
    x = x.loc[:, {'d': [1], 'm': [3, 4], 'p': [2, 1]}[k]].copy()
    x.index = ix.loc[x.index]
    assert x.index.is_monotonic_increasing
    if k == 'p':
        x = x.mask(x < 0)
        x.loc[x[2] <= 0, 2] = np.nan
    if k == 'm':
        x = x.mask(x <= -999)
        x.loc[x[4] < 0, 4] = np.nan
    if k == 'd':
        x = x.mask(abs(x) >= 9999)
    assert not np.isinf(x.values).any()
    nd = x.index.duplicated(keep=False)
    double = len(x.index[nd].unique())
    conflicts = 0
    if double:
        assert k != 'd'
        disagree = x.loc[nd].groupby(level=0).nunique(dropna=False).max(axis=1) > 1
        conflicts = int(disagree.sum())
        x = x.loc[~x.index.isin(disagree.index[disagree])]
        x = x.loc[~x.index.duplicated()]
    assert x.index.is_unique
    g = x.groupby(x.index.floor('h'))
    p = g.mean().where(g.count() >= (1 if k == 'd' else 30))
    tables[k].append(p)
    rt.append(dict(product=sources[k], month=b, primary=prov, double=double, conflicts=conflicts, records=len(a), selected=len(x), hours=len(p), valid=len(p.dropna())))
grid = pd.date_range('2022-12-01', '2026-10-01', freq='h', inclusive='left')
Q = pd.concat([pd.concat(tables[k]) for k in 'dpm'], axis=1).reindex(grid).to_numpy(float)
assert Q.shape == A.shape
save('observed', meta)
save('inventory', rt)
h = clock['h']
u = clock['issue'].astype('U13').astype('datetime64[h]')
ix = (u - t0).astype(int)
i = ix[:, None] - np.arange(2, 26)
assert i.min() > 0 and i.max() < len(A) and np.all(t0 + i[:, 0] + 2 == u)
X = {'A': A, 'Q': Q, 'Q1': Q}
print('hours', len(A), np.isfinite(A).sum(0), np.isfinite(Q).sum(0))
cov = []
for split in range(3):
    for hr in (24, 48):
        ok = (clock['code'] == split) & (h == hr)
        for label, vals in X.items():
            array = vals[i[ok] - int(label == 'Q1')]
            cov.append(dict(split=split, h=hr, product=label, calls=len(array), complete=np.isfinite(array).all((1, 2)).sum(), empty=np.isnan(array).all((1, 2)).sum(), **{k: np.isfinite(array[:, :, j]).all(1).sum() for j, k in enumerate(['dst', 'v', 'n', 'bz', 'bt'])}))
save('coverage', cov)
out = {k: np.full(len(ix), np.nan) for k in X}
logs = []
for y in range(2023, 2027):
    for lead in (24, 48):
        stop = td(f'{y - 1}-12-05')
        tr = np.arange(td(f'{y - 11}-01-01'), stop - lead - 4, 3)
        sel = (u.astype('datetime64[Y]').astype(int) + 1970 == y) & (h == lead)
        assert tr[-1] + lead + 4 < stop and stop < np.min(ix[sel]) + td(t0)
        x = all_a[:stop, :5][tr[:, None] - np.arange(2, 26)].transpose(0, 2, 1).copy().reshape(len(tr), 120)
        k = all_a[:stop, 5][tr + lead]
        valid = np.isfinite(x).all(1)
        assert np.isfinite(k).all() and max(k) <= 90
        model = HistGradientBoostingClassifier(**dict(pins['params'], loss='log_loss')).fit(x[valid], (k[valid] >= 50).astype(int))
        for lab, values in X.items():
            z = values[i[sel] - int(lab == 'Q1')].transpose(0, 2, 1).copy().reshape(sel.sum(), 120)
            out[lab][sel] = model.predict_proba(z)[:, 1]
        gap = abs(out['A'][sel] - clock['n'][sel])
        note = dict(year=y, h=lead, n=len(tr), complete=valid.sum(), available=str(start + tr[-1] + lead + 4), cutoff=str(start + stop), reissued=sel.sum(), max_error=gap.max(), mismatched=(gap > 1e-10).sum(), x_sha=sha(x.tobytes()))
        print(note, flush=True)
        logs.append(note)
save('annual', logs)
np.testing.assert_allclose(out['A'], clock['n'], atol=1e-10, rtol=0)
assert np.isfinite(np.stack(list(out.values()))).all()
np.savez_compressed('hourly.npz', A=A, Q=Q, t0=t0, **{'n' + k: v for k, v in out.items()})
digest = sha(P('hourly.npz').read_bytes())
P('hourly.sha256').write_text(digest, encoding='utf8')
print('Annual verification passed', digest)
