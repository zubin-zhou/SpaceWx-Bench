from pathlib import Path
import csv
from math import isclose
root=Path(__file__).resolve().parent
def rows(name):
    with (root/(name+'.csv')).open(encoding='utf8') as f:
        return list(csv.DictReader(f))
for x in rows('summary'):
    if x['lead']=='pool' and x['model']=='1':
        a,b,g=[float(x[k]) for k in ('base','score','gain')]
        assert int(x['n'])==2943 and isclose(a-b,g)
        print('D6',x['lag'],round(g,3),round(100*g/a,2))
for r in rows('joint'):
    if r['period']=='all' and r['i']=='1' and r['j']=='0':
        assert float(r['low'])<float(r['intact'])<float(r['high'])
        print('R2',r['block'],r['robust'])
for label in ['edited','science']:
    q={r['model']:r for r in rows('metrics') if r['period']=='all' and r['label']==label}
    for k,name in [('brier','mean'),('positive','event'),('negative','quiet')]:
        d=float(q['mlp'][k])-float(q['latest'][k])
        v,=[r for r in rows('ci') if r['label']==label and r['metric']==name]
        assert isclose(d,float(v['estimate']),abs_tol=1e-9)
        print('R3',label,name,round(d,5))
for r in rows('utility'):
    assert int(r['delta'])==int(r['cost'])*int(r['extra_hits'])-int(r['extra_false'])
