"""Reconstruct hit differences and simultaneous bands from released aggregate counts."""
from pathlib import Path
import argparse
import csv
import io
import hashlib

import numpy as np

BASE = Path(__file__).resolve().parent
PERIODS = ['1993-96', '2022-25']
SERVICES = ['P', 'TCN_W', 'TCN_S', 'TCN_B', 'TCN_H', 'TCN_Q',
            'tree_W', 'tree_S', 'tree_B', 'tree_H', 'tree_Q', 'TCN_L']
RATES = (1, 5, 10)
HOURS = (6, 12, 18, 24)
PAIRS = [(m+'_'+a, m+'_'+b) for m in ('TCN', 'tree')
         for a, b in ('WS', 'SH', 'WQ', 'QH')] + [('TCN_S', 'TCN_L'), ('TCN_L', 'TCN_H')]


def test(ok, msg):
    if not ok:
        raise ValueError(msg)


def read(path, width):
    raw = list(csv.reader(path.read_text(encoding='utf8').splitlines()))[1:]
    data = {tuple(r[:width]): r[width:] for r in raw}
    test(len(data) == len(raw), 'duplicate row')
    return data


def validate(root):
    count = read(root/'alerts.csv', 5)
    pairs = read(root/'pairs.csv', 7)
    times = read(root/'leads.csv', 5)
    test(len(count) == len(times) == 720 and len(pairs) == 2400, 'incomplete output')
    for key, vals in count.items():
        s, n, fp, events, true, *hits = map(int, vals[:-1])
        freq = np.array(times[key], dtype=int)
        hit = np.repeat(np.arange(6, 30), freq)
        test(int(key[3])*n//100 == fp and s-n >= true >= hits[0] and
             [sum(hit >= h) for h in HOURS] == hits and events >= hits[0], 'alert counts')
        test(float(vals[-1]) == np.median(hit) if len(hit) else vals[-1] == '', 'median')
        if key[2] == '-1':
            test(s == 11588 and events == 103, 'support')
    for key, vals in pairs.items():
        m, a, b, h = key[:4], *key[4:]
        total, both, lost, added, neither = map(int, vals)
        col = 5+HOURS.index(int(h))
        test(count[m+(a,)][:4] == count[m+(b,)][:4] and int(count[m+(a,)][3]) == total and
             int(count[m+(a,)][col]) == both+lost and int(count[m+(b,)][col]) == both+added and
             total == both+lost+added+neither, 'matched events')
    return count, pairs


def interval(src, counts, span):
    groups = {}
    for i, period in enumerate(PERIODS):
        n = src[f'n{i}_{span}'].astype(float)
        hits = src[f'h{i}_{span}'].astype(float)
        test(n.shape == (10001,) and hits.shape == (10001, 12, 3, 4)
             and n[0] == 103 and n.min() > 0 and np.all((0 <= hits) & (hits <= n[:, None, None, None]))
             and np.all(np.diff(hits, axis=-1) <= 0) and np.all(np.diff(hits, axis=-2) >= 0), 'draws')
        for j, pct in enumerate(RATES):
            for m, service in enumerate(SERVICES):
                raw = counts[period, 'first', '-1', str(pct), service]
                test(list(map(int, raw[5:-1])) == hits[0, m, j].tolist(), 'observed scores')
            for a, b in PAIRS:
                x, z = SERVICES.index(a), SERVICES.index(b)
                for r, h in enumerate(HOURS):
                    groups[period, str(pct), a, b, str(h)] = (hits[:, z, j, r]-hits[:, x, j, r])/n
    test(len(groups) == 240, 'family')
    scores = np.stack(list(groups.values()), axis=1)
    delta = scores[1:]-scores[0]
    se = scores[1:].std(0, ddof=1)
    test(np.all(delta[:, se == 0] == 0), 'zero spread')
    standardized = np.abs(delta[:, se > 0])/se[se > 0]
    q = float(np.quantile(standardized.max(1), 0.95))
    lower, upper = scores[0]-q*se, scores[0]+q*se
    print(span, 'days, 10000 draws,', len(groups), 'contrasts, critical %.5f, zero SE'%q,
          int((se == 0).sum()), 'positive', int((lower > 0).sum()), 'negative', int((upper < 0).sum()))
    return {k: (z, l, u) for k, z, l, u in zip(groups, se, lower, upper)}, q


def generate(root):
    counts, pairs = validate(root)
    with np.load(root/'draws.npz', allow_pickle=False) as src:
        a, u = interval(src, counts, 28)
        b, v = interval(src, counts, 56)
    stream = io.StringIO()
    out = csv.writer(stream, lineterminator='\n')
    out.writerow(['period', 'pct', 'base', 'new', 'minimum_h', 'added', 'lost', 'change',
                  'reverse_change', 'delete_low', 'delete_high', 'se28', 'lo28', 'hi28',
                  'se56', 'lo56', 'hi56', 'q28', 'q56'])
    for key in a:
        period, pct, x, z, h = key
        def margin(tie, omit):
            n, _, lost, added, _ = map(int, pairs[period, tie, str(omit), pct, x, z, h])
            return added, lost, (added-lost)/n
        gained, lost, change = margin('first', -1)
        rev = margin('last', -1)[-1]
        drop = [margin('first', j)[-1] for j in range(4)]
        score = [change, rev, min(drop), max(drop), *a[key], *b[key], u, v]
        out.writerow([*key, gained, lost]+[format(t, '.9f') for t in score])
    return stream.getvalue().encode()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, default=BASE/'summary')
    parser.add_argument('--write', type=Path)
    args = parser.parse_args()
    result = generate(args.input)
    if args.write:
        args.write.open('xb').write(result)
    else:
        test(result == (args.input/'bands.csv').read_bytes(), 'mismatch in replay')
    print('Bands SHA-256', hashlib.sha256(result).hexdigest())
