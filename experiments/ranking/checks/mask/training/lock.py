"""Seal forecasts, lock previous-year operating points and export block totals only."""
from pathlib import Path
import argparse, csv, json
import numpy as np
from storm import YEARS, SEEDS, sha, hours, bins, array_id, require

SERVICES = [k+v for k in 'OAN' for v in 'SLH'] + ['TS','TH']
ALL = SERVICES + [m+str(s) for s in SEEDS for m in SERVICES[:9]]
EVENTS = ['entry','presence','ahead']
TEST = [y for y in YEARS if y-1 in YEARS]
B = 672


def write(f, obj):
    f.open('x').write(json.dumps(obj,sort_keys=True,allow_nan=False)+'\n')


def table(f, rows):
    with f.open('x', newline='') as stream:
        w = csv.DictWriter(stream,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def seal(a):
    ledger, pred = {}, {}
    for y in YEARS:
        z, orders, starts = {}, {}, {}
        audit = json.loads((a.verified/f'{y}.json').read_bytes())
        for m in SERVICES:
            typ, v = m
            src = a.trees if typ == 'T' else (a.last if v == 'L' else a.trees) if typ == 'O' else a.new
            label = dict(O='tcn', T='tree').get(typ,typ)
            for s in (SEEDS[:1] if typ == 'T' else SEEDS):
                key = f'{y}_{label}_{v}_{s}'
                ck = src / (key+'.npz')
                d = json.loads(ck.with_suffix('.json').read_bytes())
                require(d['bundle']==sha(ck) and (d['year'],d['view'],d['seed'])==(y,v,s)
                        and d.get('kind',d.get('model'))==label, 'fit ID')
                if typ != 'T':
                    require(d['steps']==384 and d['orders']==orders.setdefault(s,d['orders']), 'same batches')
                if typ in 'AN':
                    require(audit[key][0]==d['bundle'] and 0<=audit[key][1]<3e-5 and
                            d['initial']==starts.setdefault(s,d['initial']), 'CPU audit and pairing')
                with np.load(ck, allow_pickle=False) as data:
                    p = data['p']
                    require(p.shape==(len(range(72,hours(y),3)),3) and ((0<=p)&(p<=1)).all()
                            and array_id(p)==d['predictions'], 'probabilities')
                ledger[key] = [d['bundle'],d['predictions']]
                z[m if typ=='T' else m+str(s)] = p
            if typ!='T':
                z[m] = np.stack([z[m+str(s)] for s in SEEDS]).mean(0)
        pred[y] = np.stack([z[m] for m in ALL],axis=-1)
    require(len(ledger)==232, 'complete')
    write(a.out/'sealed.json',ledger)
    return pred


def targets(cache,y):
    n = hours(y)
    active = bins(cache,y,n,False)[:,0] <= -50
    start = np.nonzero(active[24:] & ~np.lib.stride_tricks.sliding_window_view(active,25)[:,:24].any(1))[0]+24
    u = np.arange(48,n-24,3)
    e = np.column_stack((u,u,u+6))
    valid = e+24<=n
    onset = np.r_[start,2*n][np.searchsorted(start,e)]
    truth = (onset<e+24) & valid
    truth[:,1] = active[u[:,None]+np.arange(24)].any(1)
    return u, active[u-2], truth, valid, onset[:,2]


def calibration(cache,y,p):
    u,_,t,valid,_ = targets(cache,y)
    before = (u+31 < hours(y)-27*24) & valid[:,2]
    neg = before & ~t[:,2]
    k = int(neg.sum())//20
    cuts = np.sort(p[neg,2,:len(SERVICES)],axis=0)[::-1][k]
    realized = (p[neg,2,:len(SERVICES)]>cuts).sum(0)
    require((realized<=k).all(), 'calibration budget')
    return [dict(test=y+1,calibration=y,model=m,n=int(before.sum()),neg=int(neg.sum()),
                 cap=k,fp=int(realized[i]),threshold=float(cuts[i])) for i,m in enumerate(SERVICES)]


def hits(y,p,cuts,u,t,valid,onset):
    truth = t[:,2]
    alerts = (p[:,2,:len(SERVICES)]>cuts) & valid[:,2,None]
    negative = valid[:,2] & ~truth
    events = np.unique(onset[truth])
    isolated = np.r_[True,np.diff(events)>72]
    lead = np.array([np.where(alerts & ((onset==k)&truth)[:,None], k-u[:,None], 0).max(0)
                     for k in events])
    totals, matched = [], []
    for b in range(14):
        portion = (u//B==b)
        keep = events//B==b
        for i,m in enumerate(SERVICES):
            row = dict(year=y,block=b,model=m,n=int((valid[:,2]&portion).sum()),
                       neg=int((negative&portion).sum()),alerts=int(alerts[portion,i].sum()),
                       fp=int(alerts[negative&portion,i].sum()))
            for group,mask in [('all',keep),('first',keep&isolated)]:
                row[group] = int(mask.sum())
                for h in (6,18):
                    row[group+str(h)] = int((lead[mask,i]>=h).sum())
            totals.append(row)
    for k in 'OANT':
        for v in ('S' if k=='T' else 'SL'):
            for h in (6,18):
                first, second = [lead[:,SERVICES.index(k+w)]>=h for w in [v,'H']]
                for group,mask in [('all',np.ones(len(first),bool)),('first',isolated)]:
                    matched.append(dict(year=y,head=k,base=v,lead=h,group=group,n=int(mask.sum()),
                                both=int((mask&first&second).sum()),lost=int((mask&first&~second).sum()),
                                added=int((mask&~first&second).sum()),neither=int((mask&~first&~second).sum())))
    return totals, matched


def main(a):
    a.out.mkdir(parents=True)
    pred = seal(a)
    score, alerts, pairs, thresholds = [], [], [], []
    for y in YEARS:
        if y in TEST:
            c = calibration(a.cache,y-1,pred[y-1])
            thresholds.extend(c)
            write(a.out/f'lock{y}.json', c)
        u, active, truth, valid, onset = targets(a.cache,y)
        if y in TEST:
            cuts = [q['threshold'] for q in json.loads((a.out/f'lock{y}.json').read_bytes())]
            rows, matched = hits(y,pred[y],cuts,u,truth,valid,onset)
            alerts.extend(rows)
            pairs.extend(matched)
        for j,name in enumerate(EVENTS):
            loss = (pred[y][:,j]-truth[:,j,None])**2
            for b in range(14):
                for state in (0,1):
                    use = (active==state)&(u//B==b)&valid[:,j]
                    score.append(dict(year=y,event=name,block=b,active=state,n=int(use.sum()),
                                      positives=int(truth[use,j].sum()),**dict(zip(ALL,loss[use].sum(0)))))
    for name,rows in [('cuts',thresholds),('loss',score),('alarms',alerts),('matches',pairs)]:
        table(a.out/(name+'.csv'),rows)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ['cache','trees','last','new','verified','out']:
        ap.add_argument(key,type=Path)
    main(ap.parse_args())
