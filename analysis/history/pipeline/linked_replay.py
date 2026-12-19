"""Outage acceptance test on sealed D7 forecasts. Uses only 2024 cutoffs."""
from common_rich import *
from copy import copy
from collections import defaultdict
e = rep / 'experiments'
import importlib.util
spec = importlib.util.spec_from_file_location('roster', e / 'certify/rosters/run.py')
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
from support import player, objective, scoring
import tasks
from audit import endpoints
c = clockload()
arr = dict(np.load('run/option_predictions.npz'))
fb = np.load('run/fallback.npz')
idx = {k: i for i, k in enumerate(arr['ids'])}
lookup = {(u, t): i for i, (u, t) in enumerate(zip(c.issue, c.target))}
policy = [('Ridge', 'B'), ('Ridge', 'S')] + [(f, a) for f in ('Ridge', 'LightGBM', 'TCN') for a in ('R', 'SR')]
names = [f + '_' + a for f, a in policy]
ref = read_csv(out / 'thresholds.csv')
truth = read_csv(out / 'services.csv')


def build(raw, product):
    d = copy(raw)
    d.models = names[:]
    d.m = len(names)
    a, b = np.nonzero(d.ids >= 0)
    loc = np.array([idx[tasks.entrant.query_id(raw.name, raw, i, k)] for i, k in zip(a, b)])
    fixed = np.array([lookup[k] for k in zip(d.issue, d.target)])
    assert np.array_equal(arr['index'][loc], fixed[a]) and (arr['primary'][loc] == (b == 0)).all()
    p = np.tile(fb[product][fixed, None, None], (1, d.p.shape[1], d.m))
    for i, k in enumerate(d.models):
        p[a, b, i] = arr[product + '_' + k][loc]
    d.p = p
    return d


def direct(d, q, bad):
    """Choose each first surviving file, then pool alarms by target to replay the witness."""
    available = (d.ids >= 0) & ~np.isin(d.ids, bad)
    sel = np.where(available.any(1), np.argmax(available, axis=1), d.ids.shape[1])
    probs = d.p[np.arange(len(sel)), sel].reshape(2, d.t, d.m)
    flags = probs > q[:, None, :]
    y = d.y[:d.t].astype(bool)
    F = 3 * (~y[:, None] & flags.any(0)).sum(0)
    H = np.zeros(d.m, int)
    last = None
    for i in range(d.t + 1):
        if i < d.t and y[i] and (last is None):
            last = i
        if (i == d.t or not y[i]) and last is not None:
            if last > 0 and i < d.t:
                H += flags[0, last:min(last + 5, i)].any(0) | flags[1, last:min(last + 13, i)].any(0)
            last = None
    return (H, F)
tot = []
witnesses = []
maps = []
for product in ['A', 'Q']:
    v = build(tasks.outcomes(tasks.panel(tasks.BANK, tasks.entrant.PANELS[0])), product)
    q = tasks.joint_cut(v, 5)
    for i, (f, a) in enumerate(policy):
        r = next((r for r in ref if (r['product'], r['family'], r['arm']) == (product, f, a)))
        eq(q[:, i], [float(r['q24']), float(r['q48'])], 0)
    for raw in tasks.kp(joint=True):
        yr = raw.period
        d = build(raw.events.st.d, product)
        raw.names = d.models
        raw.events.st.d = d
        t = rs.alerts(raw, q, 0, False)
        if product == 'A':
            maps.extend((dict(year=yr, file_index=k, name=file, slot=d.slots[k], new_run_after=int(k + 1 in t.cuts)) for k, file in enumerate(d.files)))
        neg = scoring(t, True)[1]
        play = player(t, True)
        h, _, false = play(())
        h0, f0 = direct(d, q, ())
        eq(h, h0, 0)
        eq(false, f0, 0)
        for i, (fam, arm) in enumerate(policy):
            r = next((s for s in truth if (s['product'], s['family'], s['arm'], s['year'], s['rule']) == (product, fam, arm, yr, 'any')))
            eq([h[i], false[i]], [int(r['hits']), int(r['false_h'])], 0)
        for k in ['H', 'U']:
            ab = np.array([(i, 0) for i in range(1, d.m)]).T
            rows = endpoints(t, k, objective(t.units, neg, t, k), ab, play, True)
            for z in rows:
                i = names.index(z['a'])
                f, a = policy[i]
                label = dict(product=product, family=f, arm=a, reference='Ridge_B', year=yr, objective=k)
                assert z['b'] == 'Ridge_B'
                assert z['intact'] == (h[i] - h[0] if k == 'H' else 48 * (h[i] - h[0]) - false[i] + false[0])
                tot.append(dict(**label, intact=z['intact'], lo=z['low'], hi=z['high']))
                for side in ['low', 'high']:
                    ids = tuple(map(int, z[side + '_ids'].split()))
                    assert len(ids) <= t.cap and len(ids) == len(set(ids)) and all((0 <= v < t.n for v in ids))
                    HH, FF = direct(d, q, ids)
                    H, S, F = play(ids)
                    eq(H, HH, 0)
                    eq(F, FF, 0)
                    dh = int(H[i] - H[0])
                    df = int(F[i] - F[0])
                    du = 48 * dh - df
                    assert (dh if k == 'H' else du) == z[side]
                    witnesses.append(dict(**label, side=side, endpoint=z[side], delta_h=dh, delta_false_h=df, delta_u=du, forecast_h=H[i], reference_h=H[0], forecast_false_h=F[i], reference_false_h=F[0], count=len(ids), file_ids=' '.join(map(str, ids)), names=' '.join((d.files[v] for v in ids))))
            print(product, yr, k, 'Ridge', [(r['a'], r['intact'], r['low'], r['high']) for r in rows[:3]], flush=True)
assert len(tot) == 56 and len(witnesses) == 112
for r in tot[:]:
    if r['year'] != '2025':
        continue
    s = next((v for v in tot if v['year'] == '2026' and all((v[k] == r[k] for k in ['product', 'family', 'arm', 'objective']))))
    tot.append(dict(r, year='all', **{k: r[k] + s[k] for k in ['intact', 'lo', 'hi']}))
write('linked_bounds', tot)
write('linked_witnesses', witnesses)
write('linked_files', maps)
print('Verified 112 extrema. Two independently budgeted windows.')
