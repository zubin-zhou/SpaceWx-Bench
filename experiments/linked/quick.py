"""Two decisions from the Kp archive. Standard library only. No stored answers as input."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime, timedelta
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
from zipfile import ZipFile

ARCHIVE = 'b40e35048ff7540a596c7c532d3c6279e35b4286626c51a6539240de4037f070'
STAMP = '%Y-%m-%dT%H:%M:%SZ'
HERE = Path(__file__).resolve().parent


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def precompute(z):
    def records(name):
        data = z.read(name)
        if name.endswith('.gz'):
            data = gzip.decompress(data)
        return csv.DictReader(io.StringIO(data.decode('utf-8')))
    # No event labels yet.
    folder = 'reference/forecasts/'
    seal = json.loads(z.read(folder+'exceedance/seal.json'))
    model = {x['lead']: x['models'] for x in seal['parameters'] if x['clock'] == 'header'}
    forecasts = {}
    for file in ['exceedance/annual.csv', 'replication/base.csv.gz']:
        for r in records(folder+file):
            if file.endswith('gz') and r['fit_year'] != '2026':
                continue
            forecasts[r['issue_utc'], int(r['lead'])] = (r['target_utc'], float(r['native']))
    files = defaultdict(list)
    for path in ['data', 'data-2026']:
        for r in records('experiments/kp/'+path+'/updates.csv'):
            if r['kp_thirds']:
                files[r['target_utc']].append((r['scheduled_utc'], r['issued_utc'],
                                              int(r['kp_thirds']), r['file']))
    ledgers = {}
    for year, begin, end in [(2025, datetime(2025, 2, 1), datetime(2026, 1, 1)),
                             (2026, datetime(2026, 1, 1), datetime(2026, 10, 1))]:
        for h in [24, 48]:
            ledger = []
            t = begin
            while t+timedelta(hours=h) < end:
                now = t.strftime(STAMP)
                target, p = forecasts[now, h]
                require(target == (t+timedelta(hours=h)).strftime(STAMP), 'lead')
                x = min(max(p, 1e-6), 1-1e-6)
                logit = math.log(x/(1-x))
                def calibrate(params, extra=0.):
                    v = params['intercept']+params['coef'][0]*logit+extra
                    return 1/(1+math.exp(-v))
                ref = calibrate(model[h]['matched'])
                joint = model[h]['joint']
                pool = [(slot, name, calibrate(joint, (value/3)*joint['coef'][1]))
                        for slot, printed, value, name in sorted(files[target], reverse=True)
                        if slot and printed and max(slot, printed) <= now]
                # Both services are identical if no report survives.
                ledger.append((target, ref, pool))
                t += timedelta(hours=3)
            ledgers[year, h] = ledger
    truth = {}
    for path in ['data', 'data-2026']:
        for r in records('experiments/kp/'+path+'/observations.csv'):
            truth[r['target_utc']] = int(r['kp_thirds']) >= 15
    return ledgers, truth


def worst(local, cap):
    """Floating-point check independent of the integer interaction solver.

    local[i][mask] is gain for all uses whose last candidate in file order is i.
    The four low bits indicate losses at i, i-1, i-2, i-3. No term expansion.
    """
    cost = {(0, 0): (0., ())}
    for i, gains in enumerate(local):
        nxt = {}
        for (recent, j), (v, lost) in cost.items():
            for drop in (0, 1):
                if j+drop > cap:
                    continue
                state = 2*recent+drop
                key = (state%8, j+drop)
                c = v+gains[state]
                if key not in nxt or c < nxt[key][0]:
                    nxt[key] = (c, lost+(i,) if drop else lost)
        cost = nxt
    return [min(pair for (_, k), pair in cost.items() if k <= i) for i in range(cap+1)]


def panel(ledgers, truth, year, verbose):
    sheets = [ledgers[year, h] for h in (24, 48)]
    files = sorted({(slot, name) for ledger in sheets for _, _, pool in ledger for slot, name, _ in pool})
    index = {name: i for i, (_, name) in enumerate(files)}
    n = len(index)
    require(len(files) == n == (664 if year == 2025 else 544), 'report universe')
    cap = 5*n//100
    tables, uses, one = [], [], [0.]*n
    for ledger in sheets:
        local = [[0.]*16 for _ in files]
        for t, ref, options in ledger:
            y = truth[t]
            vals = [(index[k], 500*((ref-y)**2-(p-y)**2)/len(ledger)) for _, k, p in options]
            if not vals:
                continue
            uses.append(vals)
            i, gain = vals[0]
            require(i == max(j for j, _ in vals) and min(j for j, _ in vals) >= i-3, 'span')
            one[i] += gain-(vals[1][1] if len(vals)>1 else 0.)
            for state in range(16):
                local[i][state] += next((v for j, v in vals if not state & (1 << (i-j))), 0.)
        tables.append(local)
    def replay(mask):
        gone = set(mask)
        return math.fsum(next((v for j, v in chain if j not in gone), 0.) for chain in uses)
    single = [worst(t, cap) for t in tables]
    all_uses = [[x+y for x, y in zip(a, b)] for a, b in zip(*tables)]
    shared = worst(all_uses, cap)
    first = next(k for k, (x, _) in enumerate(shared) if x <= 0.)
    require(first == (10 if year == 2025 else 8), 'minimum failure budget')
    base = replay(())
    print(f'{year}   {n} distinct reports   {len(sheets[0])} + {len(sheets[1])} scheduled decisions')
    print('  k    separate     sum of singles      shared       replay')
    for k in sorted({0, n//100, first-1, first, cap}):
        independent = sum(t[k][0] for t in single)
        additive = base-sum(sorted((v for v in one if v > 0), reverse=True)[:k])
        v, mask = shared[k]
        direct = replay(mask)
        require(len(mask) <= k and abs(v-direct) < 1e-9 and independent <= v+1e-10, 'witness')
        print(f'{k:3d}    {independent:+.6f}     {additive:+.6f}         {v:+.6f}    {direct:+.6f}')
        if year == 2025 and k == 33:
            require(v < 0 < additive and abs(v+1.13101868) < 1e-7, 'false acceptance')
        if year == 2026 and k == 5:
            require(independent < 0 < v, 'false rejection')
        if verbose and mask:
            print('  removed', ' '.join(files[i][1] for i in mask))
    return first


def run(path, verbose=False):
    content = path.read_bytes()
    require(hashlib.sha256(content).hexdigest() == ARCHIVE, 'pinned Decisions input required')
    with ZipFile(io.BytesIO(content)) as z:
        ledgers, truth = precompute(z)
    print('Kp >= 5 | header clock | two equal leads | Brier reduction x 1000 | pass only above 0')
    for yr in [2025, 2026]:
        panel(ledgers, truth, yr, verbose)


def default_zip():
    for root in (HERE, HERE.parents[1]/'kits', HERE.parents[1]):
        path = root/'SpaceWx-Bench-Decisions.zip'
        if path.is_file():
            return path
    return Path('SpaceWx-Bench-Decisions.zip')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path, nargs='?', default=default_zip())
    parser.add_argument('--files', action='store_true')
    args = parser.parse_args()
    run(args.archive, args.files)
