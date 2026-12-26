"""Compose seven absolute scores from verified development panels. Standard library only."""
import argparse, csv, math, sys
from pathlib import Path
from collections import defaultdict
def read(f):
    with Path(f).open(encoding='utf-8-sig',newline='') as s:return list(csv.DictReader(s))
def reduce_score(rows,field):
    if not all(r.get(field) not in ('',None) for r in rows):return ''
    weights=[1 if r['task'] in ('D3','D6') else int(r['verified']) for r in rows]
    return sum(float(r[field])*w for r,w in zip(rows,weights))/sum(weights)
def evaluate(scores,reference):
    records=read(scores)
    out=[]
    for task in sorted({r['task'] for r in records}):
        if task not in {r['task'] for r in reference}:raise ValueError('Use only development D1-D7 scores')
        spec=[r for r in reference if r['task']==task]
        part=[]
        for row in spec:
            key=row['panel']
            if task=='D6':key=key.strip('/')
            values=[r for r in records if r['task']==task and r['panel'].strip('/')==key]
            if len(values)!=1:raise ValueError(f'Expected one {task} {key} panel, found {len(values)}')
            r=values[0]
            metric={'D1':'policy_RMSE_nT','D2':'policy_RMSE_nT','D3':'policy_RMSE_km/s','D4':'brier','D5':'brier','D6':'mae','D7':'brier'}[task]
            if r['metric']!=metric or int(r['verified'])!=int(row['verified']):
                raise ValueError(f'Incompatible metric or coverage for {task} {key}')
            v=float(r['score'])
            if not math.isfinite(v) or v<0 or (metric=='brier' and v>1):raise ValueError('Invalid loss')
            part.append(r)
        loss=reduce_score(part,'score')
        margin=reduce_score(spec,'ridge')-loss
        out.append(dict(task=task,metric=spec[0]['metric'],verified=sum(int(r['verified']) for r in part),
                        score=loss,ridge_minus_entry=0.0 if abs(margin)<1e-12 else margin))
    if not out:raise ValueError('No scores')
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('scores',type=Path,help='scores.csv from one complete development run')
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    try:
        records=evaluate(a.scores,read(Path(__file__).resolve().parent/'../frozen/panels.csv'))
        stream=a.out.open('x',encoding='utf-8',newline='') if a.out else sys.stdout
        writer=csv.DictWriter(stream,fieldnames=list(records[0]),lineterminator='\n')
        writer.writeheader();writer.writerows(records)
        if a.out:stream.close()
    except (ValueError,KeyError,OSError) as e:p.error(str(e))

