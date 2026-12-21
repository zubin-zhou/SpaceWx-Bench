"""Independent fit audit. Does not import the fit, preprocessing or scoring path."""
import argparse
import calendar
import datetime as dt
import hashlib
import json
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
YEARS = [1993, 1994, 1995, 1996, 2022, 2023, 2024, 2025]


def check(flag, msg):
    if not flag:
        raise ValueError(msg)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(x):
    return hashlib.sha256(np.asarray(x, dtype='<f8').tobytes()).hexdigest()


def hours(y):
    return 24*(365+calendar.isleap(y))


def load_year(folder, year, n):
    raw = folder / ('omni2_%04d.dat' % year)
    lock = HERE/'years.json'
    check(sha(lock) == '249172671cb598b6c96defc61a403c46bcfe85e421dd37ff040aafd522a5bf63'
          and sha(raw) == json.loads(lock.read_bytes())[str(year)], 'vintage')
    out = np.empty((n, 6))
    with raw.open('rb') as f:
        for i in range(n):
            fields = f.readline().split()
            check(tuple(map(int, fields[:3])) == (year, i//24+1, i%24), 'hour')
            out[i] = [float(fields[j]) for j in (40, 24, 23, 16, 8, 38)]
    check(out[:, 0].max() < 99999, 'Dst not available')
    for j, fill in enumerate((9999, 999.9, 999.9, 999.9), 1):
        out[out[:, j] == fill, j] = np.nan
    return out


def history(cache, y):
    cut = dt.date(y-1, 12, 5)
    data = np.concatenate([load_year(cache, yr, min(hours(yr), (cut-dt.date(yr, 1, 1)).days*24))
                           for yr in range(y-12, y)])
    ii = np.arange(hours(y-12)+72, len(data), 3)
    ii = ii[ii+5+2 < len(data)]
    check(ii[-1]+7 < len(data) <= ii[-1]+10, 'embargo')
    window = np.lib.stride_tricks.sliding_window_view
    raw = window(data[:, :5], 48, axis=0)[ii-73].transpose(0, 2, 1).copy(order='C')
    d = data[:, 0]
    event = (window(d, 25)[:, :-1].min(1) > -50) & (d[24:] <= -50)
    entry = window(event, 24).any(1)
    labels = np.vstack([entry[ii-48], window(d, 24).min(1)[ii-24] <= -50,
                        entry[ii-42]]).T.astype(float)
    target = np.arange(72, hours(y), 3)
    last = load_year(cache, y-1, hours(y-1))[-1]
    now = load_year(cache, y, target[-1]-25)
    test = window(np.vstack([last, now])[:, :5], 48, axis=0)[::3].transpose(0, 2, 1)
    check(len(test) == len(target) and np.all(target-73+47+2 == target-24), 'visibility')
    clock = json.loads((HERE/'clocks.json').read_bytes())[str(y)]
    check(len(ii)+1 == clock['n_fit'] and len(test) == clock['n_test'], 'grid')
    return raw, labels, test


def recency(x):
    z = x[:, :, 0]
    active = z <= -50
    last = np.full(len(z), 48)
    down = last.copy()
    for k in range(48):
        last[active[:, k]] = 47-k
        if k:
            down[active[:, k] & ~active[:, k-1]] = 47-k
    return np.stack([z[:, -1], active[:, -1], last, down], 1)


def features(x, letter, loc, sd):
    zz = np.zeros((len(x), 48, 15), dtype=np.float32)
    zz[:, :, :5] = np.nan_to_num((x-loc)/sd)
    zz[:, :, 5:10] = ~np.isnan(x)
    zz[:, :, 10:] = 1
    if letter not in 'BH':
        zz[:, 24:, ::5] = 0
    s = np.zeros((len(x), 4), dtype='f4')
    if letter in 'SH':
        t = recency(x)
        s[:, 0] = (t[:, 0]-loc[0])/sd[0]
        s[:, 1] = t[:, 1]
        s[:, 2:] = t[:, 2:]/48
    return zz, s


def conv(weights, tx, kind):
    import torch
    from torch.nn import functional as F
    torch.set_num_threads(1)
    p = {k: torch.tensor(weights[k]) for k in weights if k != 'p'}
    x, state = map(torch.tensor, tx)
    def norm(x, key):
        return F.layer_norm(x, (32,), p[key+'.weight'], p[key+'.bias'])
    scores = []
    for a, b in zip(x.split(250), state.split(250)):
        r = F.linear(F.pad(a, (0, 0, 24, 0)), p['embed.weight'], p['embed.bias'])
        for i in range(6):
            key = 'blocks.%d.' % i
            z = norm(r, key+'norm').transpose(1, 2)
            kernel = p[key+'map.weight'].reshape(32, 3, 32).transpose(1, 2)
            val = F.conv1d(F.pad(z, (2**(i+1), 0)), kernel, p[key+'map.bias'], dilation=2**i)
            r = r + F.gelu(val.transpose(1, 2))
        joint = torch.cat([norm(r[:, -1], 'norm'), b], 1)
        q = joint @ p['reduce.weight'].T + p['reduce.bias']
        if kind == 'N':
            q = F.gelu(q)
        out = joint @ p['head.weight'].T + p['head.bias'] + q @ p['expand.weight'].T
        scores.append(out.sigmoid()[:, 2:])
    return torch.cat(scores).numpy().astype(float)



def audit(a, year):
    tr, labels, test = history(a.cache, year)
    loc, sd = np.nanmean(tr, (0, 1)), np.nanstd(tr, (0, 1))
    identity = {k: sha(HERE/k) for k in ['storm.py', 'route_fit.py', 'heads.py',
                'train.py', 'fit.py', 'years.json', 'clocks.json', 'DESIGN.md']}
    out = {}
    for seed in (11, 37, 71):
        rng = np.random.default_rng(seed)
        orders = [digest(rng.permutation(len(labels))) for _ in range(12)]
        initial = set()
        for view in 'SLH':
            tx = features(test, 'H' if view == 'L' else view, loc, sd)
            if view == 'L':
                tx[0][:, 24:-1, ::5] = 0
            for kind in 'AN':
                name = f'{year}_{kind}_{view}_{seed}'
                key = a.inputs / name
                ck = key.with_suffix('.npz')
                m = json.loads(key.with_suffix('.json').read_bytes())
                check(m['code'] == identity and sha(ck) == m['bundle'] and
                      (year, kind, view, seed, len(tr), len(test)) ==
                      tuple(m[k] for k in ('year','kind','view','seed','train','test')),
                      'receipt')
                check(m['steps'] == 384 and m['orders'] == orders and len(m['losses']) == 12
                      and np.isfinite(m['losses']).all() and np.allclose(m['mu'],loc,rtol=0,atol=1e-10)
                      and np.allclose(m['sd'],sd,rtol=0,atol=1e-10), 'training')
                initial.add(m['initial'])
                with np.load(ck, allow_pickle=False) as w:
                    check(m['parameters'] == 20105 == sum(w[k].size for k in w if k!='p'), 'size')
                    check(m['predictions'] == digest(w['p']), 'forecast')
                    err = float(abs(conv(w, tx, kind)-w['p']).max())
                print(name, err, flush=True)
                check(err < 3.e-5, 'CPU')
                out[name] = [m['bundle'], err]
        check(len(initial) == 1, 'paired initializations')
    a.out.mkdir(exist_ok=True, parents=True)
    (a.out/f'{year}.json').open('x').write(json.dumps(out,sort_keys=True)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    for k in ('cache','inputs','out'):
        p.add_argument(k,type=Path)
    p.add_argument('years', type=int, nargs='+', choices=YEARS)
    a = p.parse_args()
    for year in a.years:
        audit(a, year)
