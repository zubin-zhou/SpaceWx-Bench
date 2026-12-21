"""Train L without changing fit.py or any earlier prediction file."""
import argparse
import json
import platform
from pathlib import Path
import time
import numpy as np
from storm import encode, SEEDS, YEARS, ROOT, sha, fold, require, array_id
from fit import neural, write


def expose(x, mu, sd):
    z, state = encode(x, 'S', mu, sd)
    z[:, -1, 0] = state[:, 0]
    z[:, -1, [5, 10]] = 1.
    require(np.array_equal(z[:, -1, 0], state[:, 0]) and not z[:, 24:-1, ::5].any(), 'last only')
    return z, state


def fit_l(args):
    fit = neural(args.device, args.hip_bus)
    code = {k: sha(ROOT/k) for k in ('route_fit.py', 'ROUTE.md', 'fit.py', 'storm.py',
                                    'clocks.json', 'years.json')}
    args.out.mkdir(exist_ok=True, parents=True)
    for yr in args.years:
        raw, y, test = fold(args.cache, yr)
        mu, sd = np.nanmean(raw, (0, 1)), np.nanstd(raw, (0, 1))
        y[:, :2] = (y[:, :2]-y[:, :2].mean(0))/y[:, :2].std(0)
        train, tx = (expose(x, mu, sd) for x in (raw, test))
        for seed in SEEDS:
            key = args.out/f'{yr}_tcn_L_{seed}'
            old = json.loads((args.other/f'{yr}_tcn_S_{seed}.json').read_bytes())
            start = time.perf_counter()
            pred, weights, z = fit(train, y, tx, seed)
            require(np.all((0 <= pred) & (pred <= 1)) and pred.shape == (len(test), 3), 'issued')
            for k in ('parameters', 'orders', 'steps'):
                require(old[k] == z[k], 'changed training protocol')
            file = key.with_suffix('.npz')
            write(file, dict(p=pred, **weights))
            z.update(year=yr, model='tcn', seed=seed, view='L', code=code, train=len(raw),
                     test=len(test), python=platform.python_version(), numpy=np.__version__,
                     predictions=array_id(pred), bundle=sha(file), elapsed=time.perf_counter()-start)
            key.with_suffix('.json').open('x').write(json.dumps(z, sort_keys=True, allow_nan=False)+'\n')
            print(key.name, len(raw), z['steps'], z['predictions'], flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    for k in ['cache', 'other', 'out']:
        ap.add_argument(k, type=Path)
    ap.add_argument('years', nargs='+', choices=YEARS, type=int)
    ap.add_argument('--device', default='cpu', choices=['cpu', 'cuda'])
    ap.add_argument('--hip-bus')
    fit_l(ap.parse_args())
