"""Retrospective comparisons only. Use with the sealed linked experiment."""
import argparse
import csv
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
LINK = HERE.parent / 'linked'
sys.path.insert(0, str(LINK))
from reduce_storm import read_set, MODELS, GROUPS
from storm import hours, bins, sha, require, SEEDS

PCT = (1, 5, 10)
LEADS = (6, 12, 18, 24)
NAMES = ['P'] + [m+'_'+v for m in ('TCN', 'tree') for v in 'WSBHQ'] + ['TCN_L']
PAIRS = [(m+'_'+a, m+'_'+b) for m in ('TCN', 'tree')
         for a, b in ('WS', 'SH', 'WQ', 'QH')] + [('TCN_S', 'TCN_L'), ('TCN_L', 'TCN_H')]


def write(path, header, values):
    with path.open('x', encoding='utf8', newline='') as stream:
        w = csv.writer(stream, lineterminator='\n')
        w.writerow(header)
        w.writerows(values)


def data(args, years):
    """Read all sealed probabilities before deriving their verifying labels."""
    original = json.loads((args.aggregate/'sealed.json').read_bytes())
    extra = json.loads((args.more/'sealed.json').read_bytes())
    rows = []
    for j, year in enumerate(years):
        p = read_set(args.fits, original, year)
        forecast = {v: p[:, 2, i] for i, v in enumerate(MODELS)}
        seq = []
        for seed in SEEDS:
            k = f'{year}_tcn_L_{seed}'
            f = args.last/(k+'.npz')
            require(sha(f) == extra[k], 'forecast seal')
            with np.load(f, allow_pickle=False) as src:
                seq.append(src['p'][:, 2])
        forecast['TCN_L'] = np.mean(seq, axis=0)
        u = np.arange(48, hours(year)-24, 3)
        valid = u+30 <= hours(year)
        require(len(u) == len(p) and valid.sum() == len(u)-1, 'calendar')
        active = bins(args.raw, year, hours(year), False)[:, 0] <= -50
        age = np.minimum(24, u-2-np.maximum.accumulate(np.where(active, np.arange(len(active)), -100))[u-2])
        for model in ('TCN', 'tree'):
            forecast[model+'_Q'] = forecast[model+'_W'] * (np.minimum(24, 7+age)/24.)
        prob = np.stack([forecast[m][valid] for m in NAMES], axis=1)
        require(np.all((prob >= 0) & (prob <= 1)), 'probability')
        disturbed = np.flatnonzero(active)
        onset = disturbed[np.diff(disturbed, prepend=-25) > 24]
        onset = onset[onset >= 24]
        issue = u[valid]
        candidate = np.r_[onset, 12345][np.searchsorted(onset, issue+6)]
        event = np.where(candidate < issue+30, candidate+j*10000, -1)
        rows.append((issue+j*10000, event, prob))
    return tuple(np.concatenate(g) for g in zip(*rows))


def ranks(score, reverse):
    i = np.arange(len(score))
    order = np.lexsort((-i if reverse else i, -score))
    return order, np.argsort(order)


def point(period, issue, onset, forecasts, tie, omit, counts, contrasts, histogram):
    valid = issue//10000 != omit
    u, y = issue[valid], onset[valid]
    ids = np.unique(y[y >= 0])
    negative = y < 0
    for pct in PCT:
        leads = {}
        for j, model in enumerate(NAMES):
            order = ranks(forecasts[valid, j], tie == 'last')[0]
            budget = int(negative.sum())*pct//100
            cut = np.flatnonzero(negative[order])[budget]
            ind = order[:cut]
            require(negative[ind].sum() == budget, 'false alert count')
            pos = ind[y[ind] >= 0]
            first = np.zeros(len(ids), dtype=int)
            np.maximum.at(first, np.searchsorted(ids, y[pos]), y[pos]-u[pos])
            leads[model] = first
            n = [int((first >= h).sum()) for h in LEADS]
            med = np.median(first[first > 0]) if n[0] else ''
            key = [period, tie, omit, pct, model]
            counts.append(key+[len(u), negative.sum(), budget, len(ids), len(pos), *n, med])
            histogram.append(key+np.bincount(first, minlength=30)[6:].tolist())
        for a, b in PAIRS:
            for h in LEADS:
                x, z = leads[a] >= h, leads[b] >= h
                contrasts.append([period, tie, omit, pct, a, b, h, len(ids), (x & z).sum(),
                                  (x & ~z).sum(), (~x & z).sum(), (~x & ~z).sum()])


def sampled(period_index, span, u, y, forecasts):
    """For each onset, keep the best rank by the lead in question.

    The prefix includes it iff at most budget negatives occur earlier.
    Multiply negative counts by block multiplicities in each bootstrap draw.
    Positive origins for an onset move as a group with the onset.
    """
    b = (366+span-1)//span
    nb = 4*b

    def block(hour):
        return (hour//10000)*b+(hour % 10000)//(24*span)

    g = np.random.Generator(np.random.PCG64(43072+span*11+period_index))
    weights = np.concatenate([g.multinomial(b, np.ones(b)/b, size=10000)
                              for _ in range(4)], axis=1)
    weights = np.vstack((np.ones(nb, dtype=int), weights))
    years = np.unique(u//10000)
    require(len(years) == 4 and set(block(u)).issubset(range(nb)) and len(set(block(u))) >= nb-4, 'partial blocks')
    events = np.unique(y[y >= 0])
    group = weights[:, block(events)]
    denominator = group.sum(1)
    negatives = weights @ np.bincount(block(u[y < 0]), minlength=nb)
    budgets = negatives[:, None] * np.array(PCT)//100
    require(denominator.min() > 0 and denominator.max() < 65536, 'bootstrap support')
    result = np.empty((len(weights), len(NAMES), 3, 4), np.uint16)
    for j in range(len(NAMES)):
        order, index = ranks(forecasts[:, j], False)
        no = order[y[order] < 0]
        by_block = np.vstack((np.zeros(nb, dtype=int),
                              np.eye(nb, dtype=int)[block(u[no])].cumsum(0)))
        best = np.full((len(events), len(LEADS)), len(order)+1, dtype=int)
        for z, h in enumerate(LEADS):
            at = np.flatnonzero(y-u >= h)
            np.minimum.at(best[:, z], np.searchsorted(events, y[at]), index[at])
        before = by_block[np.searchsorted(index[no], best)].reshape(-1, nb)
        # Dot products of integer counts are exactly representable in binary64.
        prior = (weights.astype(float) @ before.T.astype(float)).astype(int)
        prior = prior.reshape(len(weights), len(events), len(LEADS))
        for k in range(len(PCT)):
            yes = prior <= budgets[:, k, None, None]
            result[:, j, k, :] = (yes*group[:, :, None]).sum(1)
    require(np.all(result <= denominator[:, None, None, None]) and
            np.all(np.diff(result.astype(int), axis=-1) <= 0) and
            np.all(np.diff(result.astype(int), axis=-2) >= 0), 'nested detection counts')
    return denominator.astype(np.uint16), result


def run(cfg):
    out = cfg.output
    out.mkdir(exist_ok=False, parents=True)
    counts, contrasts, histogram, draws = [], [], [], {}
    for i, (period, years) in enumerate(GROUPS.items()):
        u, y, p = data(cfg, years)
        require(len(u) == 11588 and len(np.unique(y[y >= 0])) == 103, 'expected support')
        for tie in ('first', 'last'):
            for omit in range(-1, 4):
                point(period, u, y, p, tie, omit, counts, contrasts, histogram)
        for span in (28, 56):
            n, x = sampled(i, span, u, y, p)
            draws[f'n{i}_{span}'] = n
            draws[f'h{i}_{span}'] = x
        print(period, 'completed', flush=True)
    header = ['period', 'ties', 'omit_index', 'pct']
    write(out/'alerts.csv', header+['service', 'origins', 'negative', 'false', 'onsets',
          'positive_alerts', 'h6', 'h12', 'h18', 'h24', 'median'], counts)
    write(out/'pairs.csv', header+['base', 'new', 'hours', 'onsets', 'both', 'lost', 'added', 'neither'], contrasts)
    write(out/'leads.csv', header+['service']+['h%d'%n for n in range(6, 30)], histogram)
    np.savez_compressed(out/'draws.npz', **draws)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for key in ['raw', 'fits', 'aggregate', 'last', 'more', 'output']:
        parser.add_argument(key, type=Path)
    run(parser.parse_args())
