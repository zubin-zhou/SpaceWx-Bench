import csv,collections,itertools,sys
from pathlib import Path
from statistics import median
def load(f):
 with open(f,encoding='utf8') as z:return list(csv.DictReader(z))
def save(f,d):
 with open(f,'x',newline='',encoding='utf8') as z:
  w=csv.DictWriter(z,fieldnames=list(d[0]),lineterminator='\n');w.writeheader();w.writerows(d)
def main(out):
 out.mkdir()
 rows=load('cross3/pairs.csv')
 records=[];roll=[]
 for task in ['NY','EP']:
  for pct,kind in itertools.product(['5','1'],['two','free','prior']):
   allrows=[r for r in rows if (r['task'],r['pct'],r['mode'])==(task,pct,kind)]
   keyset=['separate','center','lead','low']
   def strict(x,k):return float(x[k])>float(x['ref'])*1e-9
   c=[]
   for y in sorted(set(r['year'] for r in allrows)):
    sub=[r for r in allrows if r['year']==y]
    assert len(sub)==6
    z=dict(task=task,year=y,pct=pct,mode=kind)
    for key in keyset:
     keep={'latest','mean','ridge','trees'}-{r['pair'].split('>')[1] for r in sub if strict(r,key)}
     assert keep
     z[key]=' '.join(sorted(keep))
    z['shrink']=int(z['separate']!=z['low'])
    z['shrink_lead']=int(z['lead']!=z['low'])
    z['novel']=sum(strict(r,'low') and not any(strict(r,k) for k in keyset[:3]) for r in sub)
    c.append(z);records.append(z)
   r=dict(task=task,pct=pct,mode=kind,pairs=len(allrows),**{k:sum(strict(x,k) for x in allrows) for k in keyset},novel=sum(x['novel'] for x in c),gate=sum(int(x['gate']) for x in allrows),shrink=sum(x['shrink'] for x in c),shrink_lead=sum(x['shrink_lead'] for x in c))
   print(*r.values());roll.append(r)
   for x in allrows:
    if strict(x,'low') and not any(strict(x,k) for k in keyset[:3]):print('novel',task,pct,kind,x['year'],x['pair'],float(x['rel'])*100)
   if kind=='two' and pct=='5':
    split=2012 if task=='NY' else 2021
    bypair=collections.defaultdict(lambda:[0,0])
    for row in allrows:
     bypair[row['pair']][int(int(row['year'])>split)]+=int(row['gate'])
    print('primary repetitions', task, dict(bypair), any(min(z)>=2 for z in bypair.values()))
 save(out/'cross_counts.csv',roll);save(out/'cross_rosters.csv',records)
 k=load('kp1/actual.csv')
 sc=load('kp1/rotations.csv')
 summary=[]
 for mode,year,fam in itertools.product(['any','first'],['2025','2026'],['strong','archive']):
  group=[r for r in k if (r['credit'],r['year'],r['family'])==(mode,year,fam)]
  vals=collections.defaultdict(dict)
  for r in sc:
   if (r['credit'],r['year'],r['family'])==(mode,year,fam):vals[int(r['offset'])][r['model']]=r
  assert all(len(g)==6 for g in vals.values()) and len(vals)==int(group[0]['other_shifts'])+2
  def cmp0(key):return sum(float(r[key])<float(r[key+'_median']) for r in group)
  def best(idx,key):
   mx=max(int(r[key]) for r in vals[idx].values())
   return ' '.join(sorted(n for n,row in vals[idx].items() if int(row[key])==mx))
  z=dict(year=year,credit=mode,family=fam,count=group[0]['count'],shifts=len(vals)-2,lossStrong=sum(float(r['S'])<=float(r['S_median'])-1 for r in group),lossUtility=cmp0('U'),bestH0=best(-1,'H'),bestH=best(0,'H'),bestU0=best(-1,'U'),bestU=best(0,'U'))
  print(*z.values());summary.append(z)
 save(out/'position.csv',summary)
if __name__=='__main__':main(Path(sys.argv[1]))
