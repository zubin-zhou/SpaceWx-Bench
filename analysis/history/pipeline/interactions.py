"""Rebuild the published interactions and test the 13 existing contrasts together."""
import numpy as np, csv
from pathlib import Path


def read_csv(f):
    with open(f, encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def write(name, rows):
    with open(name + '.csv', 'x', encoding='utf8', newline='') as stream:
        w = csv.DictWriter(stream, list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def eq(x, y):
    np.testing.assert_allclose(x, y, atol=1e-10, rtol=0)


def holm(items, src='p', key='adjusted'):
    prev = 0.0
    for k, item in enumerate(sorted(items, key=lambda a: a[src])):
        prev = min(1.0, max(prev, (len(items) - k) * item[src]))
        item[key] = prev


def gain_interval(g, d):
    x = d - d.mean()
    a, b = np.quantile(x, [0.025, 0.975])
    p = min(1.0, 2 * (1 + min((x <= g).sum(), (x >= g).sum())) / (1 + len(d)))
    return dict(gain=float(g), lo=float(g - b), hi=float(g - a), p=float(p))


def compute():
    rows = read_csv('block_sums.csv')
    result = []
    old = []
    matrix = read_csv('inputs.csv')
    for span in (28, 14, 56):
        for ref in matrix:
            k = ref['task']
            h = 0 if k == 'D3' else span
            v = [r for r in rows if r['task'] == k and r['panel'] == ref['panel'] and (int(r['span']) == h)]
            g = np.array([r['stratum'] for r in v])
            n = len(v)
            count = np.array([float(r['n']) for r in v])
            sums = np.array([[float(r[c]) for c in 'abcd'] for r in v])
            assert count.sum() == int(ref['verified'])
            if k == 'D3':
                sums /= count[:, None]
                count[:] = 1

            def sim(N):
                rng = np.random.default_rng(20261217 + h)
                draw = np.ones((N + 1, n))
                for key in np.unique(g):
                    sel = np.where(g == key)[0]
                    d = len(sel)
                    draw[1:, sel] = rng.multinomial(d, np.full(d, 1 / d), size=N)
                err = draw @ sums / (draw @ count)[:, None]
                a, b, c, d = (np.sqrt(err) if k in ['D1', 'D2', 'D3'] else err).T
                return (a - c, b - d, b - d - (a - c))
            if span == 28:
                assert n == int(ref['blocks'])
                for tag, vector in zip(('info_ridge', 'info_tree', 'interaction'), sim(2000)):
                    val = [vector[0], *np.quantile(vector[1:], [0.025, 0.975])]
                    expected = [float(ref[tag + '_' + c]) for c in ['gain', 'lo', 'hi']]
                    eq(val, expected)
                    old.append(dict(task=k, panel=ref['panel'], contrast=tag, max_error=max(abs(np.array(val) - expected))))
            r, t, z = sim(20000)
            result.append(dict(task=k, panel=ref['panel'], metric=ref['metric'], span=span, unit='orbit' if not h else 'days', blocks=n, opposite=int(r[0] * t[0] < 0), ridge=r[0], tree=t[0], **gain_interval(z[0], z[1:])))
        batch = result[-13:]
        assert len(matrix) == len(batch) == 13
        holm(batch)
    for r in result:
        entries = [x for x in result if x['panel'] == r['panel'] and x['task'] == r['task']]
        r['stable'] = int(all((x['adjusted'] <= 0.05 and np.sign(r['gain']) == np.sign(x['gain']) for x in entries)))
    write('verified_intervals', old)
    write('interaction', result)
    for r in result[:13]:
        print(r['task'], r['panel'], *[round(float(r[f]), 6) for f in ['gain', 'lo', 'hi', 'p', 'adjusted', 'stable']])
if __name__ == '__main__':
    compute()
