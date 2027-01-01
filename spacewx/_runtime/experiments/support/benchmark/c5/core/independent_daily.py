"""Validate C5 daily forecasts from COHO files and JPL vectors without fitting."""
import argparse, csv, json, math, hashlib
from collections import Counter, defaultdict
from datetime import datetime as DT, timedelta, timezone
from pathlib import Path
from statistics import fmean, pstdev
import numpy as np

BASE = Path(__file__).resolve().parent
H = timedelta(hours=1)
CUT = DT(2023, 1, 1, tzinfo=timezone.utc)


def must(ok, info):
    if not ok:
        raise ValueError(info)


def close(x, y, info):
    must(np.allclose(x, y, atol=1.e-8, rtol=0), (info, x, y))


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def run(data, out):
    summary = json.loads((out/'daily_summary.json').read_bytes())
    for file, digest in summary['hashes'].items():
        must(sha(BASE/file)==digest, file)
    receipts = json.loads((out/'public_receipts.json').read_bytes())
    def get(role):
        item = receipts['files'][role]
        f = data/item['file']
        must(sha(f)==item['sha256'] and f.stat().st_size==item['bytes'], role)
        return f
    def read(name):
        with (out/name).open(encoding='utf8') as f:
            return list(csv.DictReader(f))
    def keyed(name):
        records = read(name)
        table = {(r['mission'], DT.fromisoformat(r['issue'])): r for r in records}
        must(len(table)==len(records), name)
        return table
    roster = keyed('daily_roster.csv')
    pairs = keyed('daily_pairs.csv')
    orbits = read('orbits.csv')
    coverage = {}
    training = defaultdict(list)
    ready = {}
    checked = set()
    for mission, first in [('psp',2018), ('solo',2020)]:
        vec = json.loads(get(mission+'_orbits').read_bytes())['result'].split('$$SOE')[1].split('$$EOE')[0]
        vectors = list(csv.reader(vec.strip().splitlines()))
        origin = DT.fromtimestamp(round(((float(vectors[0][0])-2440587.5)*86400-69.184)/60)*60, timezone.utc)
        radii = []
        for idx, v in enumerate(vectors):
            must(abs((float(v[0])-float(vectors[0][0]))*4-idx)<1.e-6, '6h JPL gap')
            radii.append(math.hypot(*map(float,v[2:5]))/149597870.7)
        def radius(time):
            x=(time-origin)/H+0.5
            i=math.floor(x/6.)
            if i<0 or i+1>=len(radii):
                return -1.
            return radii[i]+(x/6.-i)*(radii[i+1]-radii[i])
        obs = {}
        seen = set()
        for yr in range(first,2026):
            for row in get(mission+'_annual_'+str(yr)).read_bytes().splitlines():
                t=DT(yr,1,1,tzinfo=timezone.utc)+H*(24*(int(row[4:8])-1)+int(row[8:11]))
                must(t.year==yr==int(row[:4]) and t not in seen,t)
                seen.add(t)
                v,n=float(row[68:76]),float(row[116:124])
                if 125<=v<=1000 and .01<=n<=9500 and .04<=radius(t)<1.05:
                    obs[t]=v
        must(len(seen)==receipts['counts'][mission]['n_input_hours'],mission)
        check_orbits = [a for a in orbits if a['mission']==mission]
        must(len(check_orbits)==receipts['counts'][mission]['n_complete_orbits'],mission)
        lastend=None
        for a in check_orbits:
            start,end,peri = [DT.fromisoformat(a[f]) for f in ('start','end','peri')]
            must((not lastend or start==lastend) and start<peri<end,a['id'])
            lastend=end
            l,r,p=[int((x-origin)/H/6) for x in (start,end,peri)]
            must(all(radii[j-1]<radii[j]>radii[j+1] for j in (l,r)) and
                 radii[p]==min(radii[l:r+1]),a['id'])
            split='train' if end<=CUT else 'test' if start>=CUT else 'crosses_cut'
            must(a['role']==split,a['id'])
            if split=='crosses_cut':
                continue
            group=mission+'_'+split
            cov=coverage.setdefault(group,dict(candidates=0,stages=Counter(),scored=0,missing_target_when_ready=0))
            i=start.replace(hour=0, minute=0, second=0)
            while i+25*H<=end:
                if i-25*H>=start:
                    key=(mission,i)
                    must(key not in checked,key)
                    checked.add(key)
                    r=roster[key]
                    latest=i-2*H
                    target=i+24*H
                    vv=[obs[i-j*H] for j in range(2,26) if i-j*H in obs]
                    six=[obs[i-j*H] for j in range(2,8) if i-j*H in obs]
                    state=('latest_missing' if latest not in obs else 'outside' if not .32<=radius(latest)<.8
                           else 'sparse_history' if len(six)<4 or len(vv)<18 else 'ready')
                    must((r['split'],r['orbit'],r['state'],int(r['hours']),r['last_bin'],r['target'],int(r['has_target']))==
                         (split,a['id'],state,len(vv),latest.isoformat(),target.isoformat(),int(target in obs)),key)
                    cov['candidates']+=1
                    cov['stages'][state]+=1
                    if state=='ready':
                        cov['scored']+=int(target in obs)
                        cov['missing_target_when_ready']+=int(target not in obs)
                        x=[obs[latest],fmean(six),fmean(vv),pstdev(vv)]
                        if split=='train' and target in obs:
                            training[mission].append((a['id'],x,obs[target]))
                        if split=='test':
                            q=pairs[key]
                            must(all(q[f]==r[f] for f in r if f!='has_target') and
                                 q['source']==('psp' if mission=='solo' else 'solo'),key)
                            close([float(q[f]) for f in ('last','avg6','avg24','std24','radius','constant')],
                                  x+[radius(latest),400],key)
                            must(q['truth']=='' if target not in obs else float(q['truth'])==obs[target],key)
                            ready[key]=x
                i+=24*H
    must(set(ready)==set(pairs) and checked==set(roster),'roster or forecasts incomplete')
    must(coverage==summary['coverage'],coverage)
    # Audit archived model coefficients by stationarity, never solving a system.
    for name,fit in summary['fit'].items():
        source,model=name.split('_')
        train=training[source]
        cnt=Counter(r[0] for r in train)
        must(sorted(cnt)==fit['training_orbits'] and len(train)==fit['n'],name)
        w=np.array([1/(len(cnt)*cnt[a]) for a,_,_ in train])
        X=np.array([v for _,v,_ in train])[:,:(1 if model=='ar' else 4)]
        y=np.array([v for _,_,v in train])
        close(w@X, fit['mean'],name)
        close(w@y, fit['intercept'],name)
        z=(X-fit['mean'])/fit['scale']
        close(w@(z*z),np.ones(z.shape[1]),name)
        close((w*(fit['intercept']+z@fit['slopes']-y))@z, -.01*np.array(fit['slopes']), name)
    losses=defaultdict(lambda:defaultdict(list))
    names=['constant','last','avg24','ar','ridge','local_ridge']
    for (m,i),x in ready.items():
        q=pairs[m,i]
        src=q['source']
        for label,model in [('ar',src+'_ar'),('ridge',src+'_ridge'),('local_ridge',m+'_ridge')]:
            f=summary['fit'][model]
            expected=f['intercept']+sum((a-b)/c*d for a,b,c,d in zip(x,f['mean'],f['scale'],f['slopes']))
            close(float(q[label]),expected,(m,i,label))
        if q['truth']:
            losses[src+'_to_'+m][q['orbit']].append([(float(q[n])-float(q['truth']))**2 for n in names])
    transfers={}
    for key,b in losses.items():
        a=summary['transfers'][key]
        must({k:len(v) for k,v in b.items()}==a['orbit_counts'],key)
        mse=np.array([np.mean(b[k],axis=0) for k in sorted(b)])
        rmse=np.sqrt(mse.mean(axis=0))
        day=np.sqrt(np.mean(np.concatenate(list(b.values())),axis=0))
        draws=np.random.default_rng(20261212).integers(0,len(b),(10000,len(b)))
        samples=np.sqrt(np.mean(mse[draws],axis=1))
        for idx,n in enumerate(names):
            close(rmse[idx],a['orbit_weighted_rmse'][n],key)
            close(day[idx],a['day_weighted_rmse'][n],key)
            if idx!=4:
                metric=a['ridge_minus_'+n]
                close(rmse[4]-rmse[idx],metric['delta'],key)
                close(np.percentile(samples[:,4]-samples[:,idx],[2.5,97.5]),metric['ci95'],key)
                must(sum(mse[:,4]<mse[:,idx])==metric['orbits_better'],n)
        transfers[key]=dict(orbits=len(b),days=sum(map(len,b.values())),orbit_weighted_rmse=dict(zip(names,rmse)))
    report=dict(status='passed',candidate_rows=len(checked),test_forecasts=len(ready),coverage=coverage,
                transfers=transfers,source_sha256={n:sha(out/n) for n in ('daily_pairs.csv','daily_roster.csv',
                'daily_summary.json','orbits.csv','public_receipts.json')},audit_sha256=sha(Path(__file__)))
    (out/'daily_audit.json').write_bytes((json.dumps(report,indent=2,sort_keys=True)+'\n').encode())
    print(len(checked),len(ready),transfers)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--data',type=Path,default=BASE/'public_input')
    p.add_argument('--out',type=Path,default=BASE/'results')
    args=p.parse_args()
    run(args.data,args.out)
