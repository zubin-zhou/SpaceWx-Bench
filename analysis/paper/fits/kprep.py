import sys,numpy as np,hashlib,json,warnings
from pathlib import Path as P
st=P('proxy/study');b=P(__file__).resolve().parents[3]
sys.path.insert(0,str(b))
sys.path.insert(0,str(b/'analysis/warnings'))
import matched as m,build
z,_,_,rows,panels,_=m.load(study=st)
c,proxy,stat=build.inputs(st)
d=dict(np.load(st/'hourly.npz'))
ix=(c.issue.astype('U13').astype('datetime64[h]')-d['t0']).astype(int)[:,None]-np.arange(25,1,-1)
tr,va,te=[c.code==i for i in range(3)]
assert max(c.target[tr])<min(c.issue[va]) and max(c.target[va])<min(c.issue[te])
def norm(x):
 center=np.nanmean(x[tr],0);scale=np.nanstd(x[tr],0);scale[scale<1e-8]=1
 return np.concatenate([np.clip(np.nan_to_num((x-center)/scale),-8,8),np.isnan(x)],-1).astype('f')
tab=np.c_[c.b,c.h]; x=norm(tab)
k=z['index'];opt=x[k].copy();opt[:,0]=(z['thirds']-np.nanmean(c.b[tr]))/np.nanstd(c.b[tr]);opt[:,2]=0
assert np.allclose(opt[c.b[k]==z['thirds']],x[k][c.b[k]==z['thirds']])
data=dict(x=x,opt=opt,index=k,ids=z['ids'],code=c.code,y=c.train,v=c.valid)
for src,ref in [('Q',[29,38]),('A',[22,16])]:
 raw=d[src][ix];_,v,n,bz,_=raw.transpose(2,0,1);bs=np.maximum(-bz,0)
 seq=np.dstack([raw,bs,v*bs/1000,n*(v/400)**2]);data[src]=norm(seq)
 with warnings.catch_warnings():
  warnings.simplefilter('ignore')
  stats=np.column_stack([seq[:,-1],np.nanmean(seq[:,-6:],1),np.nanmean(seq,1),np.nanmin(seq,1),np.nanmax(seq,1),np.isnan(seq).mean(1)])
 if src=='Q':np.testing.assert_allclose(stats,stat)
 z2,_=build.fit(c,d['n'+src],stats,m.read_csv(st/'walk/data/queries.csv'))
 assert np.array_equal(z['ids'],z2['ids'])
 sc=m.evaluate(z2,panels,dict(B=z2['Bulletin'],H=z2['History']),[],None,z2['fallback'])[0]
 print(src,[(r['model'],r['H'],r['F']) for r in sc[-2:]])
 assert [r['H'] for r in sc[-2:]]==ref
 np.savez('ref'+src+'.npz',**z2)
np.savez('kin.npz',**data)
print(hashlib.sha256(P('kin.npz').read_bytes()).hexdigest())
