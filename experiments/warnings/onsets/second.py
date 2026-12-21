"""Independent hourly onset loop, direct rank cutoffs and explicit block checks."""
import argparse
import calendar
from collections import Counter
from pathlib import Path
import csv
import hashlib
import json
from statistics import median
import sys

import numpy as np

linked = Path(__file__).resolve().parents[1]/'linked'
sys.path.insert(0, str(linked))
from verify_storm import demand, y_pred

SERVICES = ['P', 'TCN_W', 'TCN_S', 'TCN_B', 'TCN_H', 'TCN_Q',
            'tree_W', 'tree_S', 'tree_B', 'tree_H', 'tree_Q', 'TCN_L']
HORIZONS = [6, 12, 18, 24]
RATES = [1, 5, 10]


def records(args, first):
    old = argparse.Namespace(fits=args.fits, out=args.aggregate)
    targets = json.loads((linked/'years.json').read_bytes())
    l_manifest = json.loads((args.more/'sealed.json').read_bytes())
    events = set()
    positives, negatives = [], []
    for i in range(4):
        year = first+i
        values = y_pred(old, year)
        additional = []
        for s in (11, 37, 71):
            k = '%s_tcn_L_%s' % (year, s)
            path = args.last/(k+'.npz')
            demand(hashlib.sha256(path.read_bytes()).hexdigest() == l_manifest[k], 'new path digest')
            with np.load(path, allow_pickle=False) as f:
                additional.append(f['p'])
        values['TCN_L'] = sum(additional)/3
        f = (args.raw/('omni2_%s.dat'%year)).read_bytes()
        demand(hashlib.sha256(f).hexdigest() == targets[str(year)], 'input')
        d = [int(l.split()[40]) for l in f.splitlines()]
        demand(len(d) == 24*(365+calendar.isleap(year)), 'hours')
        hits = set(t for t in range(24, len(d)) if d[t] <= -50 < min(d[t-24:t]))
        for j, u in enumerate(range(48, len(d)-29, 3)):
            forecast = {k: float(v[j, 2]) for k, v in values.items()}
            options = range(u+6, u+30)
            feasible = sum(min(d[t-24:u-1], default=0) > -50 for t in options)
            for m in ('TCN', 'tree'):
                forecast[m+'_Q'] = forecast[m+'_W']*(feasible/24.)
            seq = [forecast[m] for m in SERVICES]
            observed = hits.intersection(options)
            if observed:
                t, = observed
                events.add((i, t))
                positives.append((seq, i, u, t))
            else:
                negatives.append((seq, i, u))
    demand(len(events) == 103 and len(positives)+len(negatives) == 11588, 'support')
    return sorted(events), positives, negatives


def verify(args):
    def table(k, cols):
        with (args.results/(k+'.csv')).open(encoding='utf8') as stream:
            rows = list(csv.reader(stream))[1:]
        result = {tuple(x[:cols]): x[cols:] for x in rows}
        demand(len(result) == len(rows), 'keys')
        return result
    counts = table('alerts', 5)
    leads = table('leads', 5)
    pairs = table('pairs', 7)
    n_checked, rep_checked = 0, 0
    with np.load(args.results/'draws.npz', allow_pickle=False) as raw:
        sim = {k: raw[k] for k in raw}
    for r, start in enumerate((1993, 2022)):
        period = '%s-%s'%(start, str(start+3)[2:])
        events, positive, negative = records(args, start)
        for reverse in (False, True):
            for omit in range(-1, 4):
                kept = [e for e in events if e[0] != omit]
                good = [x for x in positive if x[1] != omit]
                bad = [x for x in negative if x[1] != omit]
                first_by_model = {}
                for j, name in enumerate(SERVICES):
                    def key(rec):
                        v, i, u = rec[:3]
                        return (-v[j], -i if reverse else i, -u if reverse else u)
                    order = sorted(map(key, bad))
                    for pct in RATES:
                        fp = len(bad)*pct//100
                        cutoff = order[fp]
                        first = dict.fromkeys(kept, 0)
                        n = 0
                        for row in good:
                            if key(row) < cutoff:
                                _, i, u, t = row
                                first[i, t] = max(first[i, t], t-u)
                                n += 1
                        first_by_model[name, pct] = first
                        k = period, ('last' if reverse else 'first'), str(omit), str(pct), name
                        frequency = Counter(first.values())
                        demand(list(map(int, leads.pop(k))) == [frequency[l] for l in range(6, 30)], 'leads')
                        valid = [x for x in first.values() if x]
                        c = counts.pop(k)
                        demand(list(map(int, c[:-1])) == [len(good)+len(bad), len(bad), fp, len(kept), n]+[
                               sum(x >= h for x in valid) for h in HORIZONS], 'counts')
                        demand(float(c[-1]) == median(valid) if valid else c[-1] == '', 'median')
                        n_checked += 1
                keys = [k for k in pairs if k[:3] == (period, 'last' if reverse else 'first', str(omit))]
                demand(len(keys) == 120, 'pair coverage')
                for k in keys:
                    _, _, _, pct, a, b, h = k
                    get = lambda m: {e for e, n in first_by_model[m, int(pct)].items() if n >= int(h)}
                    x, y = get(a), get(b)
                    demand(list(map(int, pairs.pop(k))) == [len(kept), len(x & y), len(x-y), len(y-x),
                                                              len(set(kept)-(x | y))], 'pairs')
        for span, nblocks in [(28, 14), (56, 7)]:
            g = np.random.default_rng(43072+span*11+r)
            block_mult = [g.multinomial(nblocks, [1./nblocks]*nblocks, 10000) for i in range(4)]
            totals = sim['n%d_%d'%(r, span)]
            scores = sim['h%d_%d'%(r, span)]
            for ix in (0, 1, 2, 53, 3456, 9999, 10000):
                def mult(i, h):
                    return int(block_mult[i][ix-1, h//(span*24)]) if ix else 1
                demand(sum(mult(*e) for e in events) == totals[ix], 'onset sample')
                for j in range(len(SERVICES)):
                    # Materialize each sampled no-event origin, then choose the cutoff.
                    ranked = sorted((-p[j], i, u) for p, i, u in negative for _ in range(mult(i, u)))
                    for a, pct in enumerate(RATES):
                        stop = ranked[len(ranked)*pct//100]
                        for h, target in zip(HORIZONS, scores[ix, j, a]):
                            seen = {(i, t) for p, i, u, t in positive if (-p[j], i, u) < stop and t-u >= h}
                            demand(sum(mult(*e) for e in seen) == target, 'replicated threshold')
                            rep_checked += 1
    demand(not counts and not leads and not pairs, 'unverified rows')
    print('Verified', n_checked, 'cutoffs, leads and counts, 2400 matched comparisons and',
          rep_checked, 'resampled detection counts (including observed points).')


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    for opt in ['raw', 'fits', 'aggregate', 'last', 'more', 'results']:
        cli.add_argument(opt, type=Path)
    verify(cli.parse_args())
