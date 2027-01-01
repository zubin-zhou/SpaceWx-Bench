"""Score one forecast per eligible issue of a single held-out mission."""
import argparse, csv, json, math, hashlib
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict
import numpy as np

HERE=Path(__file__).resolve().parent
def check(value,msg):
    if not value: raise ValueError(msg)

def clock(q):
    v=datetime.fromisoformat(q.replace('Z','+00:00'))
    check(v.utcoffset()==timedelta(0),'UTC required')
    return v

def evaluate(directory,mission,submission,partial=False):
    ref=directory/'daily_pairs.csv'
    roster=directory/'daily_roster.csv'
    check(hashlib.sha256(roster.read_bytes()).hexdigest()=='23706b494d62ed3fa07732917763151ce2d57493fde9adb4fdae8f890272217d','roster hash mismatch')
    check(hashlib.sha256(ref.read_bytes()).hexdigest()=='b2c815c54784152099f59cd6098b59573845ee7bfee2fb565c8873aa08e1ce64','pair hash mismatch')
    with ref.open(encoding='utf8') as f:
        allrows={clock(t['issue']):t for t in csv.DictReader(f) if t['mission']==mission}
    truth={i:t for i,t in allrows.items() if t['truth']}
    pred={}
    for r in submission:
        check(r['mission']==mission,'unexpected mission')
        i,t=clock(r['issue']),clock(r['target'])
        check(i in allrows and t==i+timedelta(hours=24) and t==clock(allrows[i]['target']),'unregistered issue or lead')
        check(i not in pred,'duplicate issue')
        pred[i]=float(r['prediction_kms'])
        check(math.isfinite(pred[i]),'nonfinite prediction')
    keys=sorted(truth.keys()&pred.keys())
    check(len(keys)>0,'empty match')
    check(partial or len(pred)==len(allrows),'missing eligible issues, use --partial for a subset')
    grouped=defaultdict(list)
    for i in keys:
        t=truth[i]
        grouped[t['orbit']].append([(value-float(t['truth']))**2 for value in (pred[i],float(t['ar']),float(t['last']))])
    a=np.array([np.mean(x,axis=0) for x in grouped.values()])
    scores=np.sqrt(a.mean(axis=0))
    result=dict(mission=mission,eligible=len(allrows),submitted=len(pred),scorable=len(truth),matched=len(keys),orbits=len(a),
        orbit_weighted_rmse_kms=dict(zip(['submitted','source_ar','persistence'],scores.tolist())))
    if len(a)>1:
        draw=np.random.default_rng(20261212).integers(len(a),size=(10000,len(a)))
        sim=np.sqrt(a[draw].mean(axis=1))
        for j,name in [(1,'source_ar'),(2,'persistence')]:
            result['minus_'+name]=dict(delta=float(scores[0]-scores[j]),ci95=np.quantile(sim[:,0]-sim[:,j],[.025,.975]).tolist())
    return result

def selftest(d):
    summary=json.loads((d/'daily_summary.json').read_bytes())
    for m in ('psp','solo'):
        with (d/'daily_pairs.csv').open(encoding='utf8') as f:
            a=[dict(mission=m,issue=t['issue'],target=t['target'],prediction_kms=t['ridge']) for t in csv.DictReader(f) if t['mission']==m]
        r=evaluate(d,m,a)
        ref=summary['transfers'][('psp' if m=='solo' else 'solo')+'_to_'+m]
        for new,old in [('persistence','last'),('source_ar','ar')]:
            check(np.allclose(r['minus_'+new]['ci95'],ref['ridge_minus_'+old]['ci95'],atol=1e-6,rtol=0),'CI mismatch')
            check(abs(r['minus_'+new]['delta']-ref['ridge_minus_'+old]['delta'])<1e-6,'delta mismatch')
        check(r==evaluate(d,m,a[::-1]),'order dependence')
        sub=evaluate(d,m,a[::2],True)
        check(0<sub['matched']<r['matched'],'partial failed')
        for bad in (a+a[:1],[],a[1:],[dict(a[0],mission='earth')],[dict(a[0],prediction_kms='nan')],
                    [dict(a[0],target=a[0]['issue'])],[dict(a[0],issue='2000-01-01T00:00:00Z')]):
            try:evaluate(d,m,bad)
            except ValueError:continue
            raise RuntimeError('invalid input accepted')
        print(m, r['matched'], 'OK')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=HERE/'results')
    p.add_argument('--mission',choices=['psp','solo'])
    p.add_argument('--csv',type=Path)
    p.add_argument('--partial',action='store_true')
    p.add_argument('--selftest',action='store_true')
    args=p.parse_args()
    if args.selftest:selftest(args.out)
    else:
        check(args.mission and args.csv,'supply --mission and --csv')
        with args.csv.open(encoding='utf-8-sig',newline='') as f:
            print(json.dumps(evaluate(args.out,args.mission,csv.DictReader(f),args.partial),indent=2))
