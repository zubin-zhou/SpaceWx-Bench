"""Training archive sensitivity on the proxy. No validation or test bulletin is replaced."""
from pathlib import Path
import csv, sys, hashlib, argparse
import numpy as np
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'analysis/warnings'))
import matched as m
from build import inputs, ridge


def supplement(c):
    # Key by target day and bin. Only releases already timelined by IEM are eligible.
    options = {}
    with (ROOT / 'experiments/kp/wire.csv').open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            if row['state'] != 'chosen' or not row['scheduled_utc'].startswith('2023'):
                continue
            clocks = [row[k] for k in ('scheduled_utc','issued_utc','wmo_utc')]
            assert all(clocks) and max(clocks) < '2024-02-01'
            for day in (1,2):
                dt = np.datetime64(clocks[0][:10]) + np.timedelta64(day, 'D')
                for h in range(0,24,3):
                    target = f'{dt}T{h:02d}:00:00Z'
                    options.setdefault(target, []).append((clocks[0], max(clocks), int(row[f'day{day}_h{h:02d}'])))
    revised = c.b.copy()
    slots = set()
    for i in np.flatnonzero((c.code == 0) & np.isnan(c.b)):
        ok = [v for v in options.get(c.target[i], []) if v[1] <= c.issue[i]]
        if ok:
            slot, _, value = max(ok)
            assert c.issue[i] < c.target[i] < '2024' and 0 <= value <= 27
            revised[i] = value
            slots.add(slot)
    added = np.flatnonzero(np.isnan(c.b) & np.isfinite(revised))
    keep = np.ones(len(c.b), bool)
    keep[added] = False
    np.testing.assert_array_equal(revised[keep], c.b[keep])
    assert np.all(c.code[added] == 0)
    print('Extra editions, calls, days:', len(slots), len(added), len(set(c.target[added].astype('U10'))))
    for code in range(3):
        for h in (24,48):
            idx = (c.h == h) & (c.code == code)
            print(code, h, idx.sum(), np.isfinite(c.b[idx]).sum(), np.isfinite(revised[idx]).sum())
    return revised, added


def main(study, folder, inspect):
    c, proxy, history = inputs(study)
    tr, va, te = [c.code == i for i in range(3)]
    assert max(c.target[tr]) < min(c.issue[va]) and max(c.target[va]) < min(c.issue[te])
    revised, added = supplement(c)
    if inspect:
        return
    z, _, _, _, panels, _ = m.load(study=study)
    np.testing.assert_array_equal(z['proxy'], proxy)

    from wx_metrics import detect
    from spacewx.core import read
    v = panels[0]
    neg = np.flatnonzero(v.y == 0)
    results, daily, events = [], [], []
    grid = (0.001, 0.1, 1.)
    h = c.h
    services = ('Bulletin','History')
    reference = {}
    assert len(neg) == 2559
    # Establish the training counterfactuals before reading test outcomes.
    designs = [('original',c.b), ('filled',revised)]
    groups = {}
    for day in np.unique(c.target[added].astype('U10')):
        ids = sorted((i for i in added if c.target[i][:10] == day), key=lambda i:(h[i],c.target[i]))
        signature = tuple((int(h[i]), c.target[i][11:13]) for i in ids)
        groups.setdefault(signature, []).append(ids)
    print('Day layouts (number of days, calls per day)',[(len(g),len(g[0])) for g in groups.values()])
    g = np.array(max(groups.values(), key=len))
    for offset in range(1,len(g)):
        x = revised.copy()
        x[g] = revised[np.roll(g, offset, axis=0)]
        np.testing.assert_array_equal(np.sort(x[added]),np.sort(revised[added]))
        designs.append((f'rotation{offset}',x))
    def train(b, name):
        a = np.c_[b,h] if name == 'Bulletin' else np.c_[b,h,history]
        data = NS(x=a[tr], mask=np.isfinite(a[tr]), y=c.train, weight=np.full(tr.sum(),1/tr.sum()))
        fs = [ridge(data, alpha, True) for alpha in grid]
        best = np.argmin([np.mean((fn(NS(x=a[va]))-c.valid)**2) for fn in fs])
        return a,fs,int(best)

    def freeze(a,fn,name):
        # Same value and lead must predict identically for Bulletin, including ties.
        pred = fn(NS(x=a))
        if name == 'Bulletin':
            for lead in (24,48):
                for x in np.unique(a[:,0][np.isfinite(a[:,0])]):
                    idx = (a[:,1]==lead) & (a[:,0]==x)
                    if idx.any():
                        pred[idx] = pred[idx][0]
        pred = np.where(np.isfinite(c.b),pred,z['fallback'])
        valid = pred[v.ix].reshape(2,-1)
        q = m.recount.calibrate(valid,v.ties,neg)
        assert m.recount.alert(valid,v.ties,q)[:,neg].any(0).sum() == 127
        return pred,q

    plans = []
    for design,b in designs:
        np.testing.assert_array_equal(b[~tr], c.b[~tr])
        for name in services:
            a,fs,best = train(b,name)
            if design == 'original':
                reference[name] = best
            for key,index in [(design,best)] + ([('fixed_penalty',reference[name])] if design == 'filled' else []):
                pred,q = freeze(a,fs[index],name)
                if key == 'original':
                    for p in panels:
                        base = m.score_options(p,z[name],z['fallback'])[:,0]
                        np.testing.assert_allclose(pred[p.ix],base,atol=1e-10,rtol=0)
                plans.append((key,name,grid[index],pred,q))
    truth = {r['target_utc']:int(r['gfz']) for r in read('KP','verify')}
    for p in panels[1:]:
        p.y = np.array([truth[t] for t in p.t])
    hist = {}
    for key,name,alpha,pred,q in plans:
        each = []
        for p in panels[1:]:
            risk = pred[p.ix].reshape(2,-1)
            flags = m.recount.alert(risk,p.ties,q)
            e = detect(p.t,p.y,flags)
            loss = ((risk-p.y)**2).mean(axis=0)
            assert np.all(p.t[::8].astype('U10') == p.t[7::8].astype('U10'))
            each.append(np.stack([e.hit,e.false,loss/4824],axis=1).reshape(-1,8,3).sum(1))
            if not key.startswith('rotation'):
                for j in e.onset:
                    events.append(dict(design=key,model=name,onset=p.t[j],notice=e.hours[j]))
        hist[key,name] = np.vstack(each)
        H,F,L = hist[key,name].sum(0)
        results.append(dict(design=key,model=name,penalty=alpha,cut24=q[0][0],cut48=q[1][0],hits=int(H),false_hours=int(F),brier=L))
        if not key.startswith('rotation'):
            print(key, name, alpha, int(H), int(F), round(L,8))
    assert [(a['hits'],a['false_hours']) for a in results[:2]] == [(29,1089),(38,1077)]
    np.testing.assert_allclose([a['brier'] for a in results[:2]],[.044683,.045184],atol=5e-7,rtol=0)
    # Cross-check against the release runner, which predicts every eligible version.
    from build import fit
    from wx_metrics import read_csv
    for key,b in [('original', c.b),('filled',revised)]:
        model_inputs = NS(**{**vars(c), 'b':b})
        base,_ = fit(model_inputs,proxy,history,read_csv(study/'walk/data/queries.csv'))
        np.testing.assert_array_equal(base['fallback'],z['fallback'])
        scores,_,checks,_ = m.evaluate(base,panels,{n:base[n] for n in services},[],None,base['fallback'])
        for row in scores:
            if row['year'] != 'all':
                continue
            v, = [a for a in results if a['model']==row['model'] and a['design']==key]
            assert row['H']==v['hits'] and row['F']==v['false_hours']
            np.testing.assert_allclose(row['brier'],v['brier'],atol=1e-12,rtol=0)
        assert {(a['onset'],a['model'],a['notice_h']) for a in checks} == {
            (a['onset'],a['model'],a['notice']) for a in events if a['design']==key}
    rng = np.random.default_rng(20261222)
    def weights(n):
        x=(rng.integers(n,size=(3000,(n+26)//27))[:,:,None]+np.arange(27))%n
        return np.stack([np.bincount(row,minlength=n) for row in x.reshape(3000,-1)[:,:n]])
    w = np.column_stack([weights(len(p.t)//8) for p in panels[1:]])
    def gap(k):
        return hist[k,'History']-hist[k,'Bulletin']
    vals = [int(gap(k)[:,0].sum()) for k,_ in designs[2:]]
    print('Rotated hit gaps',min(vals),np.median(vals),max(vals))
    intervals = []
    for key in ('original','filled','fixed_penalty'):
        d = gap(key)
        for label,x in [('gap',d),('change',d-gap('original'))]:
            if key == 'original' and label == 'change':
                continue
            a,b = np.quantile(w@x,[.025,.975],axis=0)
            for i,metric in enumerate(('hits','false_hours','Brier')):
                intervals.append(dict(design=key,metric=metric,contrast=label,value=x[:,i].sum(),low=a[i],high=b[i]))
            print(key,label,x.sum(0),a,b)
        for date,vec in zip(np.concatenate([p.t[::8] for p in panels[1:]]),d):
            daily.append(dict(design=key,date=date[:10],hits=int(vec[0]),false_hours=int(vec[1]),brier_contribution=vec[2]))
    folder.mkdir(parents=True,exist_ok=False)
    for name,rows in [('services',results),('contrasts',intervals),('events',events),('daily',daily)]:
        with (folder/(name+'.csv')).open('w',newline='') as f:
            wr=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
            wr.writeheader()
            wr.writerows(rows)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--inspect',action='store_true')
    args=parser.parse_args()
    main(args.study,args.out,args.inspect)
