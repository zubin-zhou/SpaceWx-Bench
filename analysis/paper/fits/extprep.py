from pathlib import Path as P
import csv,hashlib,numpy as np
a=P('arrays/D6/fixed')
d=[np.load(a/(p+'.npz')) for p in ('train','val','test')]
assert 'y' not in d[-1] and max(d[0]['target'])<min(d[1]['issue']) and max(d[1]['target'])<min(d[2]['issue'])
store={}
for p in d:
 for i,c in zip(p['issue'],p['x'][:,0]):
  assert i[10:]=='T23:00:00Z'
  date=np.datetime64(i[:10],'D').astype(int)
  assert np.isclose(store.setdefault(date,c),c,equal_nan=True)
data={i:{} for i in [21,45,69]}
stats=[]
for label,part in zip('avt',d):
 x=part['x'];now=part['issue'].astype('U10').astype('datetime64[D]').astype(int)
 date=part['target'].astype('U10').astype('datetime64[D]').astype(int)
 assert np.array_equal(24*(date-now)-3,x[:,-1])
 his=np.array([[store.get(i,np.nan) for i in line] for line in now[:,None]-np.arange(80,-1,-1)])
 np.testing.assert_allclose(his[:,-1],x[:,0],equal_nan=True)
 if label=='a':mu=np.nanmean(his[:,-1])
 ok=np.isfinite(his);idx=np.maximum.accumulate(np.where(ok,np.arange(81),-1),axis=1)
 z=np.where(idx<0,mu,np.take_along_axis(his,idx,axis=1))
 assert np.isfinite(z).all()
 stats.append((int((idx[:,0]<0).sum()),int((~ok[:,-1]).sum())))
 for h,t in data.items():
  select=x[:,-1]==h;t[label]=z[select];t[label+'_date']=part['target'][select]
  if label!='t':t['y'+label]=part['y'][select]
print(stats);assert stats==[(327,90),(111,26),(294,63)]
for h,t in data.items():
 assert [len(t[k]) for k in 'avt']==[2192,694,1004]
 np.savez('F'+str(h)+'.npz',**t)
print('checked')
