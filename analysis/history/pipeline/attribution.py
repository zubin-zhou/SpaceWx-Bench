"""Bounded post-hoc analysis of the surprising decision result. No fitting on test."""
from evaluate import *
get()
check()
basekey = ('Q', 'Ridge', 'B')
new = ('Q', 'Ridge', 'R')
x = event[basekey]
z = event[new]
groups = []
n = len(tt)
for yr, ix in ind.items():
    js = np.flatnonzero(ix)
    a = test[ix]
    for l, r in zip(np.where(np.diff(np.r_[0, a, 0]) == 1)[0], np.where(np.diff(np.r_[0, a, 0]) == -1)[0]):
        if l > 0 and r < len(a):
            groups.append(js[l:r])
assert len(groups) == 104


def metrics(flags):
    flags = np.asarray(flags)
    if flags.ndim == 2:
        flags = flags[None]
    hits = np.column_stack([flags[:, 0, g[:5]].any(1) | flags[:, 1, g[:13]].any(1) for g in groups])
    H = hits.sum(1)
    F = 3 * (flags.any(1) & (test == 0)).sum(1)
    return np.column_stack([H, F, 48 * H - F])


def family():
    entries = []
    for product in primary:
        ref = (product, 'Ridge', 'B')
        for m in fam:
            for a in ['R', 'SR']:
                key = (product, m, a)
                con = 0
                exact = metrics(event[key])[0] - metrics(event[ref])[0]
                for yr, s in ind.items():
                    b, rich = [detect(tt[s], test[s], event[k][:, s]) for k in [ref, key]]
                    con += uncertainty(b, rich, day_boot(tt[s], n=20000, seed=20261219 + int(yr)))[:, 2]
                lo, hi = np.quantile(con, [0.025, 0.975])
                adj = gain_interval(exact[2], con)
                entries.append(dict(product=product, family=m, arm=a, hits=exact[0], false_h=exact[1], delta_u48=exact[2], percentile_l=lo, percentile_h=hi, centered_l=adj['lo'], centered_h=adj['hi'], p=adj['p']))
    holm(entries)
    write('event_family', entries)
    for t in entries:
        print(*[t[k] for k in ['product', 'family', 'arm', 'delta_u48', 'percentile_l', 'percentile_h', 'p', 'adjusted']])


def sources():
    detail = []
    alt = []
    c0 = c.b[te][ti]
    for tag, flags in [('B', x), ('R', z)]:
        for hh, mask in [('24', [1, 0]), ('48', [0, 1]), ('joint', [1, 1])]:
            v = flags & np.array(mask, bool)[:, None]
            h, f, u = metrics(v)[0]
            detail.append(dict(model=tag, leads=hh, hits=h, false_h=f, u48=u, alarm_bins=v.any(0).sum()))
        for j, g in enumerate(groups):

            def earliest(k):
                where = [(int(h - 3 * l), h, c0[i, idx], idx) for i, h in enumerate((24, 48)) for l, idx in enumerate(g) if k[i, idx] and h - 3 * l >= 12]
                return max(where) if where else (0, 0, np.nan, None)
            b = earliest(x)
            r = earliest(z)
            if tag == 'R' and b[0] != r[0]:
                alt.append(dict(onset=tt[g[0]], notice_b=b[0], notice_r=r[0], lead_r=r[1], kp_thirds=int(r[2]) if np.isfinite(r[2]) else '', target=tt[r[3]] if r[3] != None else ''))
    write('lead_decomposition', detail)
    print(detail)


def sim():
    """Use three diagnostic references. The permutations condition on realized alert counts."""
    draws = 5000
    batch = 100
    bb = c.b[te][ti]
    yy = tt.astype('U4').astype(int)
    pv = np.where(np.isfinite(c.b[va]), vals[basekey], fallback['Q'][va])[vi][:, val == 0]
    ps = pservice[basekey]
    N = pv.shape[1]
    cap = N * 5 // 100

    def jitter(rng):
        """Break ties lexicographically. Only validation negatives determine the common rank."""
        ranks = []
        u = rng.random((batch, *pv.shape))
        for i in [0, 1]:
            j = np.lexsort((-u[:, i, :], -np.broadcast_to(pv[i], (batch, N))), axis=-1)
            ranks.append(j[:, :cap + 1])
        order = np.stack(ranks, axis=1)
        res = []
        for k, mat in enumerate(order):
            used = set()
            for j in range(cap + 1):
                used.update(mat[:, j].tolist())
                if len(used) > cap:
                    break
            assert len(set(mat[:, :j].ravel())) == cap or len(set(mat[:, :j].ravel())) == cap - 1
            q = pv[[0, 1], mat[:, j]][:, None]
            w = u[k, [0, 1], mat[:, j]][:, None]
            res.append((ps > q) | (ps == q) & (rng.random(ps.shape) > w))
        return np.stack(res)

    def strata(joint):
        ids = []
        for sel in ([0, 1],) if joint else ([0], [1]):
            groups0 = {}
            for i in np.where(np.isfinite(bb[sel]).all(0))[0]:
                groups0.setdefault((yy[i], *bb[sel, i]), []).append(i)
            for v in groups0.values():
                if len(v) > 1 and np.any(np.ptp(z[sel][:, v].astype(int), axis=1)):
                    ids.append((sel, np.asarray(v)))
        return ids

    def shuffle(rng, groups0):
        a = np.broadcast_to(z, (batch, 2, n)).copy()
        for leads, idx in groups0:
            order = idx[np.argsort(rng.random((batch, len(idx))), axis=1)]
            for i in leads:
                a[:, i, idx] = z[i, order]
        assert np.all(a.sum(2) == z.sum(1)) and (not (a[:, ~np.isfinite(bb)] != z[~np.isfinite(bb)]).any())
        return a
    result = []
    all_draw = {}
    for j, name in enumerate(('bulletin_random_ties', 'same_counts_by_lead', 'same_counts_joint')):
        rng = np.random.default_rng(20261220 + j)
        ids = strata(j == 2)
        samples = np.vstack([metrics(jitter(rng) if not j else shuffle(rng, ids)) for _ in range(draws // batch)])
        all_draw[name] = samples
        for k, label in enumerate(('H', 'F', 'U48')):
            w = samples[:, k]
            target = metrics(z)[0, k]
            a, b, d = np.quantile(w, [0.025, 0.5, 0.975])
            result.append(dict(control=name, metric=label, mean=w.mean(), low=a, median=b, high=d, observed=target, share_at_least=np.mean(w >= target), draws=draws))
            print(name, label, w.mean(), a, b, d, target, np.mean(w >= target), flush=True)
    write('conditional', result)
    np.savez_compressed(base / 'diagnostic.npz', **all_draw)
family()
sources()
sim()
