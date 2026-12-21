from core import *
import outage as o
rank={r['id']:int(r['rank']) for r in rd('options/audit_rank.csv')}
age={r['id']:r['p'] for r in rd('preds/age.csv')}
wr('preds/hybrid.csv',[dict(id=r['id'],p=age[r['id']] if rank[r['id']] else r['p']) for r in rd('preds/base.csv')])
o.fixed=[];o.results=[];o.ordinary=[]
pred=[Path('preds/base.csv'),Path('preds/hybrid.csv')]
for t in tasks.kp(pred,joint=True):
 assert np.array_equal(t.events.alert[:,[0,4],6],t.events.alert[:,[0,4],7])
 o.compute(t,'control')
wr('control.csv',o.results)
wr('control_intact.csv',o.fixed)
wr('control_masks.csv',o.ordinary)
for mode,path in [('age','age'),('primary','age'),('control','hybrid')]:
 pred=[Path('preds/base.csv'),Path('preds/'+path+'.csv')]
 for joint in ([True] if mode=='primary' else [False,True]):
  for t in tasks.kp(pred,joint=joint):
   old=rd('control.csv' if mode=='control' else 'age.csv') if joint else rd(E/('certify/options/tables/kp/'+('backup_pairs' if mode=='control' else 'ordinary')+'.csv'))
   h,f=p.scoring(t,mode!='primary')
   for key in (['H','F','U24','U48','U96'] if joint else ['H','U48']):
    us=h if key=='H' else [tasks.unit(u.keys,-u.v,u.label) for u in f] if key=='F' else [tasks.unit(u.keys,u.v*int(key[1:]),u.label) for u in h]+f
    tmp=p.copy(t);tmp.units=[u for u in us if len(u.keys)]
    const=sum(int(u.v[0,7]-u.v[0,6]) for u in us if not len(u.keys))
    a,b=p.guarantees.reverse(tmp,[(7,6)])[0]
    if joint:r,=[r for r in old if r['mode']==mode and r['year']==t.period and r['metric']==key and r['family']=='default']
    else:r,=[r for r in old if r['period']==t.period and r['key']==key[0] and {r['a'],r['b']}=={'entry','other'}]
    lo,hi=int(r['low']),int(r['high'])
    if r['a']=='entry':lo,hi=-hi,-lo
    assert (lo,hi)==(a+const,b+const),(mode,t.period,key,lo,hi,a,b)
   print('reverse passed',mode,joint,t.period,flush=True)
