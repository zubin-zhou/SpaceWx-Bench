"""Replay frozen fits on eligible earlier bulletins without using test outcomes."""
from models_rich import *
base = P('run')
assert sha(P(__file__).with_name('models_rich.py')) == json.loads((base / 'env.json').read_bytes())['code']
names = [('Ridge', 'B'), ('Ridge', 'S')] + [(f, a) for f in ('Ridge', 'LightGBM', 'TCN') for a in ('R', 'SR')]
st = P('walk')
rows = read_csv(st / 'data/queries.csv')
lookup = {(u, t): i for i, (u, t) in enumerate(zip(c.issue, c.target))}
idx = np.array([lookup[row['issue_utc'], row['target_utc']] for row in rows])
b = np.array([round(float(row['bulletin_kp']) * 3) for row in rows])
ranks = {r['id']: int(r['rank']) for r in read_csv(st / 'option_index.csv')}
pr = np.array([ranks[r['id']] == 0 for r in rows])
assert len(idx) == 29868 and pr.sum() == len(set(idx))
eq(c.n[idx], np.array([float(r['native']) for r in rows]))
eq(c.b[idx[pr]], b[pr])
same = c.b[idx] == b
ans = {'index': idx, 'thirds': b, 'primary': pr, 'ids': np.array([r['id'] for r in rows])}
stats = []
for case in ['A', 'Q']:
    tab, stat, seq = make(case)
    for fam, arm in names:
        key = '_'.join([case, fam, arm])
        meta = json.loads((base / (key + '.json')).read_bytes())
        vals = np.load(base / (key + '.npz'))
        assert meta['choice'] == meta['grid'][np.argmin(meta['valid'])]
        ref = np.r_[np.full(tr.sum(), np.nan), vals['valid'], vals['test']][idx]
        if fam == 'TCN':
            xx = norm(tab)
            zz = norm(seq)
            if 'S' not in arm:
                xx[:, [0, 3]] = 0
            train = tab[tr, 1]
            x = xx[idx].copy()
            x[:, 1] = np.clip((b - np.nanmean(train)) / np.nanstd(train), -8, 8)
            x[:, 4] = 0
            eq(xx[idx][same], x[same], 0)
            z = zz[idx]
            saved = torch.load(str(base / (key + '.pt')), map_location='cpu', weights_only=True)
            assert len(saved) == 3
            batch = 768
            nn0 = len(idx)
            pad = -nn0 % batch
            x, z = [torch.from_numpy(np.concatenate((m, m[:pad]))) for m in (x, z)]
            out = []
            for state in saved:
                net = Network()
                net.load_state_dict(state)
                net.eval()
                with torch.no_grad():
                    result = torch.cat([net(xx0, zz0).sigmoid() for xx0, zz0 in zip(x.split(batch), z.split(batch))]).numpy().astype(float)[:nn0]
                out.append(result)
            pred = np.mean(out, axis=0)
        else:
            X = tab[:, [0, 1, 2] if 'S' in arm else [1, 2]]
            if 'R' in arm:
                X = np.column_stack([X, stat])
            x = X[idx].copy()
            x[:, int('S' in arm)] = b
            if fam == 'Ridge':
                fn = ridge(Obj(x=X[tr], mask=np.isfinite(X[tr]), weight=np.full(tr.sum(), 1 / tr.sum()), y=y), meta['choice'], True)
                pred = fn(Obj(x=x))
            else:
                tree = lgb.Booster(model_file=str(base / (key + '.txt')))
                pred = tree.predict(x, num_iteration=meta['choice'], num_threads=2)
        assert np.isfinite(pred).all() and 0 <= pred.min() and (pred.max() <= 1)
        err = abs(ref[same] - pred[same]).max()
        print(key, len(pred), same.sum(), err, flush=True)
        eq(ref[same], pred[same], 1e-12 if fam != 'TCN' else 1e-07)
        pred[same] = ref[same]
        if arm == 'B':
            for h in (24, 48):
                for k in np.unique(b):
                    sl = (c.h[idx] == h) & (b == k)
                    if not sl.any():
                        continue
                    assert np.ptp(pred[sl]) < 1e-12
                    hit = sl & same
                    if hit.any():
                        assert np.ptp(pred[hit]) == 0
                        pred[sl] = pred[hit][0]
        for ix in np.flatnonzero(pr):
            assert pred[ix] == ref[ix]
        ans[key] = pred
        stats.append(dict(product=case, family=fam, arm=arm, option_count=len(idx), primary=pr.sum(), identical_input=same.sum(), max_diff=err, choice=meta['choice'], sha=sha(base / (key + '.npz'))))
np.savez_compressed(base / 'option_predictions.npz', **ans)
write('option_alignment', stats)
