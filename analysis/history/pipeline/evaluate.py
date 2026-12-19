"""Read outcome data only after saving predictions. Score the official and matched alternatives."""
from common_rich import *
from spacewx.core import read
import itertools
base = P('run')
c = clockload()
tr, va, te = [c.code == j for j in range(3)]
truth = {r['target_utc']: int(r['gfz']) for r in read('KP', 'verify')}
y = np.array([truth[t] for t in c.target[te]])
yt = c.target[te]
lead = c.h[te]
year = yt.astype('U4')
fallback = dict(np.load(base / 'fallback.npz'))
vals = {}
prob = {}
seedscores = {}
fits = []
event = {}
pservice = {}
cutlog = []
fam = ['Ridge', 'LightGBM', 'TCN']
types = ['B', 'S', 'R', 'SR']
products = ['A', 'Q', 'AQ', 'Q1']
primary = ['A', 'Q']
vt, vi, _ = join_leads(c.issue[va], c.target[va], c.h[va], c.h[va])
tt, ti, _ = join_leads(c.issue[te], yt, lead, lead)
eq(y[ti[0]], y[ti[1]])
eq(c.valid[vi[0]], c.valid[vi[1]])
assert len(tt) == 4824 and len(vt) == 2656 and (y[lead == 24].sum() == 231) and (np.isnan(c.b[te][ti]).sum() == 630)
years = ['2025', '2026']
ind = {k: tt.astype('U4') == k for k in years}
test = y[ti[0]]
val = c.valid[vi[0]]


def get():
    """Reuse the original bulletin vector under measurement-only shifts to avoid floating-point drift."""
    for m in fam:
        for arm in types:
            for pr, sw in [('A', 'AQ'), ('Q', 'Q1')]:
                f = base / ('_'.join([pr, m, arm]) + '.npz')
                obj = json.loads(f.with_suffix('.json').read_bytes())
                arr = np.load(f)
                fit = dict(product=pr, family=m, arm=arm, choice=obj['choice'], valid=min(obj['valid']), seconds=obj['seconds'], sha=sha(f))
                for g, l in zip(obj['grid'], obj['valid']):
                    fit['candidate_' + str(obj['grid'].index(g) + 1)] = f'{g} {l:.10f}'
                fits.append(fit)
                for src, key in [(pr, 'test'), (sw, 'shift')]:
                    z = (src, m, arm)
                    prob[z] = arr[key]
                    vals[z] = arr['valid']
                    if arm == 'B' and key == 'shift':
                        eq(arr[key], arr['test'], 1e-08 if m == 'TCN' else 0)
                        prob[z] = arr['test']
                if m == 'TCN':
                    seedscores[pr, arm] = arr['seedtest']
                    eq(seedscores[pr, arm].mean(0), arr['test'])
    for pr, m, arm in prob:
        z = (pr, m, arm)
        trainpr = {'AQ': 'A', 'Q1': 'Q'}.get(pr, pr)
        vp = np.where(np.isfinite(c.b[va]), vals[z], fallback[trainpr][va])[vi]
        tp = np.where(np.isfinite(c.b[te]), prob[z], fallback[pr][te])[ti]
        q, r = cuts(val, vp)
        flags = tp > q[:, None]
        assert r['negative'] == 2559 and r['cap'] == 127 and (r['used'] <= 127)
        cutlog.append(dict(product=pr, family=m, arm=arm, **r))
        pservice[z] = tp
        event[z] = flags
    for m in fam:
        for pr in products:
            eq(prob[pr, m, 'B'], prob['A', m, 'B'], 0)


def check():
    rr = read_csv(rep / 'analysis/primary/kp_reference.csv')
    ref = read_csv(rep / 'analysis/policy/results/r1_scores.csv')
    assert np.array_equal(tt, [r['target'] for r in rr])
    for tag, arm, benchmark in [('Bulletin', 'B', 0.04441620078815487), ('Combined', 'S', 0.0444398772262996)]:
        z = ('A', 'Ridge', arm)
        eq(np.mean((prob[z][lead == 24] - y[lead == 24]) ** 2), benchmark)
        a = event[z]
        b = a[0] + 2 * a[1]
        assert (b == [int(r[tag]) for r in rr]).all(), (arm, np.count_nonzero(b != [int(r[tag]) for r in rr]))
        for yr, idx in ind.items():
            r = next((v for v in ref if v['model'] == tag and v['year'] == yr and (v['scenario'] == 'available')))
            eq(float(r['brier']), np.mean((pservice[z][:, idx] - test[idx]) ** 2))
            ev = detect(tt[idx], test[idx], a[:, idx])
            eq([ev.hit.sum(), ev.false.sum()], [int(r['hits']), int(r['false_hours'])])
    print('Bulletin + Fusion matched: all 9648 lead decisions each', flush=True)


def brier():
    single = json.loads((rep / 'analysis/primary/bulletin.json').read_bytes())['D7']
    bulletin = c.b[te]
    v = (bulletin - single['mean']) / single['sd']
    strong = np.where(np.isfinite(v), 1 / (1 + np.exp(-(v * single['coef'] + single['intercept']))), single['training_rate'])
    eq(((strong - y) ** 2)[lead == 24].mean(), single['check_brier'])
    table = []
    effects = []
    diff = []
    seedrows = []
    for period in ['all'] + years:
        for h in (24, 48):
            tags = list(prob)
            if h == 24:
                tags += [('A', 'Cal', 'B')]
            p = np.column_stack([prob[k] if k in prob else strong for k in tags])
            use = (lead == h) & (year == period if period != 'all' else True)
            P0 = p[use]
            Y = y[use]
            e = (P0 - Y[:, None]) ** 2
            for j, (pr, m, arm) in enumerate(tags):
                table.append(dict(product=pr, family=m, arm=arm, year=period, h=h, n=len(Y), positive=sum(Y), brier=e[:, j].mean(), **rank_metrics(Y, P0[:, j])))
            for span in [28, 14, 56] if period == 'all' and h == 24 else [28]:
                blocks, sample = block_scores(yt[use], e, span, 20261219 + 700 + span)
                settings = dict(year=period, h=h, span=span, n=len(Y), blocks=blocks)
                deltas = {}
                for pr in products:
                    for m in fam:
                        for ref, arm in [('B', 'S'), ('B', 'R'), ('B', 'SR'), ('S', 'SR'), ('S', 'R'), ('R', 'SR')] + ([('Cal', a) for a in types] if h == 24 else []) + ([('Ridge-B', a) for a in types] if m != 'Ridge' else []):
                            a = tags.index(('A', 'Cal', 'B') if ref == 'Cal' else (pr, 'Ridge', 'B') if ref == 'Ridge-B' else (pr, m, ref))
                            b = tags.index((pr, m, arm))
                            g = sample[:, a] - sample[:, b]
                            con = e[:, a] - e[:, b]
                            deltas[pr, m, ref, arm] = g
                            effects.append(dict(product=pr, family=m, reference=ref, entry=arm, **settings, **gain_interval(g[0], g[1:]), positive=con[Y == 1].sum() / len(Y), quiet=con[Y == 0].sum() / len(Y), adjusted=''))
                            if m == 'TCN' and pr in primary and (ref in types) and (span == 28):
                                eg = (seedscores[pr, ref][:, use] - Y) ** 2 - (seedscores[pr, arm][:, use] - Y) ** 2
                                seedrows.append(dict(product=pr, reference=ref, entry=arm, **settings, **{str(k): l.mean() for k, l in zip(seeds, eg)}))
                for old, new in [('A', 'Q'), ('A', 'AQ'), ('Q', 'Q1')]:
                    for m in fam:
                        for tag in ('S', 'R', 'SR'):
                            g = deltas[new, m, 'B', tag] - deltas[old, m, 'B', tag]
                            diff.append(dict(current=old, alternative=new, family=m, arm=tag, **settings, **gain_interval(g[0], g[1:]), adjusted=''))
    for span in (14, 28, 56):
        for rows, size in [(effects, 12), (diff, 6)]:
            sel = [r for r in rows if r['year'] == 'all' and r['h'] == 24 and (r['span'] == span) and (r['product'] in primary and (r['reference'], r['entry']) in [('B', 'R'), ('S', 'SR')] if rows is effects else r['alternative'] == 'Q' and r['arm'] in ['S', 'R'])]
            assert len(sel) == size
            holm(sel)
            if span == 28:
                for r in sel:
                    print(r.get('product', 'delta'), r['family'], r.get('entry', r.get('arm')), *[round(r[k] * 1000000.0, 2) for k in ['gain', 'lo', 'hi']], round(r['adjusted'], 5))
    for k, z in [('brier', table), ('gains', effects), ('source_change', diff), ('seeds', seedrows), ('fits', fits), ('thresholds', cutlog)]:
        write(k, z)
if __name__ == '__main__':
    if '--check' in sys.argv:
        fam = ['Ridge']
    get()
    check()
    if '--check' not in sys.argv:
        brier()
