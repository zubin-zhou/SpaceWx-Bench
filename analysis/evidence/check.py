"""Audit paper results from the released CSVs. Python 3.11, standard library."""
from pathlib import Path
from datetime import datetime
import math,csv
root=Path(__file__).resolve().parent
def read(name):
 with (root/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def subset(rows,**keys):
 return [r for r in rows if all(r[k]==str(v) for k,v in keys.items())]
def one(rows,**keys):
 a,=subset(rows,**keys)
 return a
def eq(x,y):
 assert math.isclose(float(x),float(y),rel_tol=0,abs_tol=1e-10),(x,y)
def holm(rows,p='p',result='holm'):
 running=0.
 for j,r in enumerate(sorted(rows,key=lambda r:float(r[p]))):
  running=min(1.,max(running,(len(rows)-j)*float(r[p])))
  eq(r[result],running)
def synthesis():
 # Table 15 includes overlapping targets. Count the signs of the two point estimates.
 from collections import Counter
 panels=read('inputs')
 assert sorted(set(r['task'] for r in panels))==['D'+str(i) for i in range(1,8)]
 counts=Counter()
 for r in panels:
  gains=[]
  for model in ('ridge','tree'):
   change=float(r[model+'_min'])-float(r[model+'_full'])
   eq(change,r['info_'+model+'_gain'])
   assert change!=0
   gains.append(change)
  counts[sum(x>0 for x in gains)]+=1
 assert counts=={2:7,1:5,0:1}
 print('Table 15, both improve / opposite / both worsen:',counts[2],counts[1],counts[0])
 rows=subset(read('../matched/results/r1_summary'),scope=2026)
 value={r['service']:48*int(r['hits'])-int(r['false_hours']) for r in rows}
 for r in rows:eq(value[r['service']],r['U48'])
 assert value=={'Always_cal':-147,'Bulletin':-33,'Combined':-36}
 print('2026 utility vs silence',value,'Fusion minus Measurements',value['Combined']-value['Always_cal'])
 # A strict order is recorded with the leading service first.
 for days in (7,27,54):
  orders=subset(read('orders'),task='T1',metric='H',length=days)
  assert len(orders)==len({(r['period'],r['a'],r['b']) for r in orders})==110
  strict=[r for r in orders if float(r['lower'])>0]
  assert Counter(r['kind'] for r in strict)=={'separate':13,'added':15}
  assert all(int(r['draws'])==999 and int(r['strict_a'])<.95*999 for r in strict)
 print('Table 20, strict hit orders: 13 separate, 28 shared, 0 retained at 95% in time resampling')
 strict_rows=read('strict')
 assert len(strict_rows)==28
 assert sum(int(r['solo_low'])>0 or int(r['solo_high'])<0 for r in strict_rows)==13
 assert {(r['period'],r['a'],r['b'],float(r['lower'])) for r in strict}=={(r['year'],r['a'],r['b'],float(r['low'])) if int(r['low'])>0 else (r['year'],r['b'],r['a'],-float(r['high'])) for r in strict_rows}
 ex=one(strict_rows,year=2026,a='linear',b='tab')
 assert [int(ex[k]) for k in ('intact','solo_low','solo_high','low','high','Hmin','Fmin')]==[4,-1,9,1,6,1,75]
 assert list(map(int,ex['min_ids'].split()))==list(range(86,102))+[181]
 print('Linear vs Tabular: separate [-1, 9], shared [1, 6]. At the lower endpoint, 1 hit and 75 extra false hours.')
def run():
 synthesis()

 scores=read('scores')
 assert len(scores)==87
 for r in scores:eq(r['score'],r['v6'])
 pairs=[r for r in read('pairwise') if r['days'] in ('0','28')]
 for group,counts,combined in [('open',[40,113,29,12,3,64,2],243),('common',[0,6,1,5,1,9,2],16)]:
  g=subset(pairs,group=group)
  holm(g,'p_large','global_holm')
  assert sum(float(r['global_holm'])<=.05 for r in g)==combined
  for i,n in enumerate(counts,1):
   task='D'+str(i);z=subset(g,task=task);holm(z)
   assert sum(float(r['holm'])<=.05 for r in z)==n
   for r in z:
    def loss(k):return float(one(scores,task=task,model=r[k])['score'])
    eq(loss('other')-loss('better'),r['margin'])
  print(group,sum(counts),'/',len(g),'within tasks,',combined,'with joint adjustment')
 for task,m in [('D4','ridge'),('D5','mlp'),('D7','mlp')]:
  b=subset(read('binary'),task=task,period='all')
  best=one(b,model=m);logit=one(b,model='bulletin_logit')
  s=one(read('skill_intervals'),task=task,model=m)
  eq(float(logit['brier'])-float(best['brier']),s['bulletin_minus_model'])
  assert float(s['delta_lo'])<0<float(s['delta_hi'])
  print(task, 'Brier skill (%%) leader %.2f, one bulletin %.2f'%(100*float(s['bss']),100*float(logit['bss'])))
 storms=subset(read('event_scores'),sample='strong',period='all')
 tree=one(storms,model='LightGBM');linear=one(storms,model='ridge')
 for k in ('event_rmse','min_mae'):
  eq(float(linear[k])-float(tree[k]),tree[k+'_gain'])
  print('Dst gain in',k,'%.2f [%.2f, %.2f]'%tuple(float(tree[k+'_'+s]) for s in ('gain','lo','hi')))
 for r in read('grid_detection'):
  if r['model'] in ('LightGBM','channel_attention','CatBoost','ridge'):
   assert int(r['positive'])==88 and int(r['hit'])==(8 if r['model']=='ridge' else 0)
 calls=read('clock_check');d=subset(calls,lead=24)
 assert len(d)==4840 and sum(int(r['d4_same']) for r in d)==4796
 assert sum(r['d4_3rd_deadline']>r['issue'] for r in d)==604
 assert sum(not r['version'] for r in calls)==630
 for r in calls:
  assert max(r['printed'],r['version'])<=r['issue']
  assert (datetime.fromisoformat(r['target'].replace('Z','+00:00'))-datetime.fromisoformat(r['issue'].replace('Z','+00:00'))).total_seconds()==3600*int(r['lead'])
 tests=[]
 for family in ('ridge','logit'):
  f=subset(read('forecast'),family=family,fit='all',year='pooled',lead=24)
  for ref in ('Native','Bulletin'):
   x=one(read('effects'),family=family,fit='all',lead=24,year='pooled',reference=ref,entry='Combined')
   eq(float(one(f,model=ref)['brier'])-float(one(f,model='Combined')['brier']),x['gain'])
   eq(float(x['positive_contribution'])+float(x['negative_contribution']),x['gain'])
   if ref=='Bulletin':tests.append(x)
   print('Fusion vs',ref,family,'Brier gain %.8f'%float(x['gain']))
 holm(tests,'p','holm_primary')
 ledger=read('onsets')
 for r in subset(read('warnings'),family='V6',year='pooled'):
  events=subset(ledger,family='V6',quiet_h=r['quiet_h'],match=r['match'])
  lead=[(int(e[r['baseline']]),int(e['Combined'])) for e in events]
  eq(r['events'],len(lead));eq(r['added'],sum(a==0<b for a,b in lead));eq(r['lost'],sum(a>0==b for a,b in lead))
  eq(r['lead_hours_change'],sum(b-a for a,b in lead))
  eq(r['u48_change'],48*(int(r['added'])-int(r['lost']))+int(r['saved_h']))
  print('Kp',r['quiet_h'],r['match'],r['baseline'],'+'+r['added'],'-'+r['lost'])
 june=one(ledger,family='V6',quiet_h=3,match='any',onset='2026-06-05T12:00:00Z')
 target='2026-06-05T15:00:00Z'
 row=one(d,target=target)
 assert row['printed']=='2026-06-04T12:30:00Z' and row['issue']=='2026-06-04T15:00:00Z'
 sample=next(r for r in read('example') if r['target_utc']==target and float(r['bulletin_kp'])>4)
 for m,col,h in [('Bulletin','latest',0),('Combined','both',21)]:
  cut=float(one(read('../policy/results/r1_calibration'),model=m)['q24'])
  p=float(sample[col])
  assert (p>cut if h else p==cut) and int(june[m])==h
 for path,k in [('V6',57),('own_missing_fixed_cut',51),('own_missing_refit_cut',-123)]:
  eq(sum(int(i['saved_h']) for i in subset(read('fallback'),path=path)),k)
 print('June threshold tie, 21-hour notice and the three false-hour contrasts verified.')
if __name__=='__main__':
 if not __debug__:raise RuntimeError('Run without -O')
 run()
