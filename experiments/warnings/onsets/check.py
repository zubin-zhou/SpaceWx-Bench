"""Independent reading of the paired family and published manuscript points."""
import csv
import math
from pathlib import Path
import numpy as np

src = Path(__file__).resolve().parent/'summary'


def rows(name):
    return list(csv.DictReader((src/(name+'.csv')).read_text(encoding='utf8').splitlines()))


def check():
    services = ['P', 'TCN_W', 'TCN_S', 'TCN_B', 'TCN_H', 'TCN_Q',
                'tree_W', 'tree_S', 'tree_B', 'tree_H', 'tree_Q', 'TCN_L']
    estimates = rows('bands')
    assert len(estimates) == 240
    with np.load(src/'draws.npz', allow_pickle=False) as data:
        arrays = {k: data[k].astype(int) for k in data}
    for days in ['28', '56']:
        top = np.zeros(10000)
        cells = []
        for line in estimates:
            index = str(int(line['period'] == '2022-25'))+'_'+days
            a = [1, 5, 10].index(int(line['pct']))
            b = (int(line['minimum_h'])//6)-1
            x = arrays['h'+index][:, :, a, b]
            counts = x[:, services.index(line['new'])]-x[:, services.index(line['base'])]
            y = counts/arrays['n'+index]
            assert counts[0] == int(line['added'])-int(line['lost'])
            assert abs(y[0]-float(line['change'])) < 6e-10
            boot = y[1:]
            sd = math.sqrt(float(boot@boot-boot.sum()**2/len(boot))/(len(boot)-1))
            assert sd > 0 and abs(sd-float(line['se'+days])) < 6e-10
            np.maximum(top, abs(boot-y[0])/sd, out=top)
            cells.append((line, sd, y[0]))
        top.sort()
        q = top[9499]*0.95+top[9500]*0.05
        for line, sd, p in cells:
            assert abs(q-float(line['q'+days])) < 6e-10
            for key, endpoint in [('lo', p-sd*q), ('hi', p+sd*q)]:
                assert abs(endpoint-float(line[key+days])) < 6e-10
            assert p-sd*q < 0 < p+sd*q
    truth = {'1993-96': {'TCN_S': (32, 11, 11.5), 'TCN_H': (33, 12, 11),
                          'tree_S': (36, 18, 17.5), 'tree_H': (37, 18, 16)},
             '2022-25': {'TCN_S': (41, 13, 14), 'TCN_H': (45, 15, 15),
                          'tree_S': (52, 25, 16.5), 'tree_H': (45, 17, 16)}}
    for row in rows('alerts'):
        if (row['ties'], row['omit_index'], row['pct']) != ('first', '-1', '5'):
            continue
        assert int(row['false']) == 538 and int(row['onsets']) == 103
        group = truth[row['period']]
        if row['service'] in group:
            assert group.pop(row['service']) == (int(row['h6']), int(row['h18']), float(row['median']))
    assert all(not group for group in truth.values())
    sh = [r for r in estimates if (r['base'], r['new'], r['pct'], r['minimum_h']) ==
          ('TCN_S', 'TCN_H', '5', '6')]
    assert sorted((int(r['added']), int(r['lost'])) for r in sh) == [(4, 3), (9, 5)]
    print('Independent check passed for both 240-contrast families and all paper rows.')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Enable assertions')
    check()
