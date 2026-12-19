"""Keep episode definitions and fallback policy fixed. Thresholds are calibrated on 2024 alone."""
from evaluate import *


def source_changes(keys, dd, boots):
    """Keep dates paired when contrasting two within-product changes."""
    effects = []
    for old, new in [('A', 'Q'), ('A', 'AQ'), ('AQ', 'Q'), ('Q', 'Q1')]:
        for arm in ('S', 'R', 'SR'):
            for yr in ['all'] + years:
                def vector(src, mode):
                    k = (src, 'Ridge', mode)
                    v = dd[yr][k]
                    totals = [v.hit.sum(), v.false.sum(), v.hours.sum()]
                    return np.vstack([totals, boots[yr][:, keys.index(k), :]])

                z = vector(new, arm) - vector(new, 'B') - vector(old, arm) + vector(old, 'B')
                H, F, L = z.T
                row = dict(old=old, new=new, arm=arm, year=yr)
                for field, a in [('hits', H), ('saved_false_h', -F), ('u48', 48*H-F), ('notice_h', L)]:
                    row[field] = int(a[0])
                    row[field+'_lo'], row[field+'_hi'] = np.quantile(a[1:], [.025, .975])
                effects.append(row)
    write('source_event_change', effects)


def replays():
    scores = []
    effects = []
    evrows = []
    swaps = []
    raw = []
    keys = list(event)
    for first in [False, True]:
        for quiet in [3, 24]:
            if quiet == 24 and first:
                continue
            diag = 'any' if quiet == 3 and (not first) else 'first' if first else 'quiet24'
            dd = {}
            boots = {}
            offset = 0
            for yr, idx in ind.items():
                T = tt[idx]
                y0 = test[idx]
                scores0 = {k: detect(T, y0, event[k][:, idx], quiet, first) for k in keys}
                for k, v in scores0.items():
                    pr, m, arm = k
                    for i in v.onset:
                        evrows.append(dict(rule=diag, product=pr, family=m, arm=arm, onset=T[i], notice_h=v.hours[i]))
                ref = scores0[keys[0]]
                assert len(ref.onset) == (64 if yr == '2025' else 40) if quiet == 3 else True
                mat = np.column_stack([np.column_stack([v.hit, v.false, v.hours]) for v in scores0.values()])
                bs = day_boot(T, n=3000, seed=20261219 + int(yr))(mat).reshape(3000, len(keys), 3)
                dd[yr] = scores0
                boots[yr] = bs
            dd['all'] = {k: Obj(**{a: np.concatenate([getattr(dd[yr][k], a) for yr in years]) for a in ['hit', 'false', 'hours', 'onset']}) for k in keys}
            boots['all'] = boots['2025'] + boots['2026']
            if diag == 'any':
                source_changes(keys, dd, boots)
            for period in ['all'] + years:
                sel = ind[period] if period in years else np.ones(len(tt), bool)
                for k in keys:
                    pr, m, arm = k
                    obs = dd[period][k]
                    settings = dict(rule=diag, product=pr, family=m, arm=arm, year=period)
                    H = int(obs.hit.sum())
                    F = int(obs.false.sum())
                    scores.append(dict(**settings, n=len(obs.onset), hits=H, false_h=F, u48=48 * H - F, total_notice_h=obs.hours.sum(), brier=np.mean((pservice[k][:, sel] - test[sel]) ** 2)))
                    pairs = [(pr, 'Ridge', 'B'), (pr, 'Ridge', 'S'), (pr, m, 'B'), (pr, m, 'S')]
                    if pr == 'Q':
                        pairs.extend([('A', m, arm), ('A', 'Ridge', 'B')])
                    if pr == 'AQ':
                        pairs.extend([('A', m, arm), ('A', 'Ridge', 'B')])
                    if pr == 'Q1':
                        pairs.extend([('Q', m, arm)])
                    for other in dict.fromkeys(pairs):
                        if other == k:
                            continue
                        ref = dd[period][other]
                        delta = boots[period][:, keys.index(k)] - boots[period][:, keys.index(other)]
                        limits0 = limits(np.c_[delta[:, 0], -delta[:, 1], 48 * delta[:, 0] - delta[:, 1], delta[:, 2]])
                        ch = change(ref, obs)
                        assert H == ch['added'] + ch['shared'] and ch['u48_change'] == 48 * ch['net_hits'] + ch['saved_h']
                        effects.append(dict(**settings, ref_product=other[0], ref_family=other[1], ref_arm=other[2], **ch, **limits0))
                        if period == 'all' and diag == 'any' and (other == (pr, 'Ridge', 'B')):
                            for j in np.flatnonzero(obs.hours != ref.hours):
                                swaps.append(dict(**settings, onset=tt[j], old_notice_h=ref.hours[j], notice_h=obs.hours[j]))
            if diag == 'any':
                for i, u in enumerate(tt):
                    for k in keys:
                        pr, m, arm = k
                        raw.append(dict(target=u, product=pr, family=m, arm=arm, p24=pservice[k][0, i], p48=pservice[k][1, i], alert24=int(event[k][0, i]), alert48=int(event[k][1, i])))
            if diag == 'any':
                x = next((r for r in effects if r['year'] == 'all' and (r['product'], r['family'], r['arm'], r['ref_product'], r['ref_family'], r['ref_arm']) == ('A', 'Ridge', 'S', 'A', 'Ridge', 'B')))
                eq([x[a] for a in ['added', 'lost', 'saved_h', 'u48_change', 'lead_hours_change', 'u48_change_lo', 'u48_change_hi']], [1, 2, 57, 9, -90, -153, 168])
            if quiet == 24:
                assert len(dd['all'][keys[0]].onset) == 59
    for f, r in [('services', scores), ('event_effects', effects), ('events', evrows), ('changes', swaps)]:
        write(f, r)
    save(base / 'service_predictions.csv', raw)
    for r in effects:
        if r['year'] == 'all' and r['rule'] == 'any' and (r['ref_product'] == r['product']) and (r['ref_family'] == 'Ridge') and (r['ref_arm'] == 'B') and (r['product'] in primary):
            print(r['product'], r['family'], r['arm'], *[r[k] for k in ['added', 'lost', 'hits', 'saved_h', 'u48_change', 'u48_change_lo', 'u48_change_hi']])
if __name__ == '__main__':
    get()
    check()
    replays()
