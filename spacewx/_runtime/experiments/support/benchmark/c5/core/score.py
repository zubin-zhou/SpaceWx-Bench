"""C5 v0.1. No validation-based tuning. Compare on identical orbit cells."""
import json
from argparse import ArgumentParser
import numpy as np
import pandas as pd
from build import HERE, profile, digest, CUT, Path

def fit(train):
    w=1./train.groupby('orbit').orbit.transform('size').to_numpy()
    w=w/w.sum()
    y=train.q50.to_numpy()
    def design(z):
        return np.column_stack((np.ones(len(z)),np.log(z.r/0.5),np.where(z.phase=='in',-1.,1.)))
    x=design(train)
    beta=np.linalg.solve(x.T@(w[:,None]*x)+np.diag([0,.01,.01]),x.T@(w*y))
    bmeans={b:float(np.average(y[train.bin==b],weights=w[train.bin==b])) for b in sorted(train.bin.unique())}
    h=profile(train.r,1.,30.)-1
    z=np.stack((np.ones(len(h)),h),axis=1)
    base,inc=np.linalg.lstsq(z*np.sqrt(w)[:,None],y*np.sqrt(w),rcond=None)[0]
    def curve(a):
        p=profile(train.r,a,30.)
        b=w.dot(y*p)/w.dot(p*p)
        return (float(w.dot((y-b*p)**2)),float(a),float(b))
    _,amp,level=min(curve(a) for a in [0.,.35]+([inc/base] if base>0 and 0<=inc/base<=.35 else []))
    def predict(held):
        return pd.DataFrame(dict(const400=400.,mean=w.dot(y),by_bin=held.bin.map(bmeans),
                 curve=level*profile(held.r,amp,30.),ridge=design(held)@beta),index=held.index)
    return predict,dict(n_orbits=int(train.orbit.nunique()),cells=len(train),source=sorted(set(train.orbit)),
           mean=float(w.dot(y)),bin_means={str(k):v for k,v in bmeans.items()},curve_level=level,curve_amplitude=amp,
           ridge=beta.tolist())

def mse(z,cols):
    return z[cols].sub(z.q50,axis=0).pow(2).groupby(z.orbit).mean()

def describe(z,common):
    cols=['const400','mean','curve','ridge']+(['by_bin','same_star_bin'] if common else [])
    assert z[cols].notna().all().all()
    m=mse(z,cols)
    point=m.mean()**.5
    res={'target_orbits':len(m),'cells':len(z),'valid_hours':int(z.hours.sum()),
         'rmse':point.to_dict(),'representative_radius_au':[float(z.r.min()),float(z.r.max())]}
    if not common or len(m)<2: return res
    rng=np.random.default_rng(20261212)
    draws=rng.integers(len(m),size=(10000,len(m)))
    sample=np.sqrt(m.to_numpy()[draws].mean(axis=1))
    for cmp,base in [('by_bin','mean'),('by_bin','same_star_bin'),('curve','mean'),('ridge','mean')]:
        diff=sample[:,cols.index(cmp)]-sample[:,cols.index(base)]
        loo=((m.sum()-m)/(len(m)-1))**.5
        res[cmp+'_minus_'+base]={'delta':float(point[cmp]-point[base]),'ci95':np.quantile(diff,[.025,.975]).tolist(),
          'loo_target_minmax':np.quantile(loo[cmp]-loo[base],[0,1]).tolist(),'orbits_better':int((m[cmp]<m[base]).sum())}
    return res

def main(out):
    if not __debug__: raise RuntimeError('Checks require Python without -O')
    receipt=json.loads((out/'receipts.json').read_bytes())
    assert digest(out/'orbits.csv')=='66dae4853ffb9a63259d0f3fded5734b67f1464e8c81ee3cc72b8d279384d1a9'
    assert digest(out/'panel.csv')=='5a275c5fa4273df9e8fe560b6c000b420616ab5a57c1ae3de43ce5052593db4a'
    assert receipt['panel_sha256']==digest(out/'panel.csv') and receipt['protocol_sha256']==digest(HERE/'protocol.md')
    cells=pd.read_csv(out/'panel.csv')
    orbit=pd.read_csv(out/'orbits.csv',parse_dates=['start','end'])
    assert (orbit.loc[orbit.role=='train','end']<=CUT).all() and (orbit.loc[orbit.role=='test','start']>=CUT).all()
    assert cells.merge(orbit,left_on=['mission','orbit','partition'],right_on=['mission','id','role'],validate='many_to_one').shape[0]==361
    assert not cells.duplicated(['orbit','phase','bin']).any()
    old=cells[cells.partition=='train']
    assert set(old[old.mission=='psp'].bin)&set(old[old.mission=='solo'].bin)=={6,7,8,9}
    cal=old[old.bin.between(6,9)]
    lo=cal.groupby('mission').r.min().max()
    hi=cal.groupby('mission').r.max().min()
    result={'common_support_au':[float(lo),float(hi)],'units':'km/s','fit':{},'transfers':{}}
    frames=[]

    for src,dst in [('psp','solo'),('solo','psp')]:
        a=cal[cal.mission==src]
        test=cells[(cells.mission==dst)&(cells.partition=='test')].copy()
        generate,result['fit'][src]=fit(a)
        within,_=fit(cal[cal.mission==dst])
        test=test.join(generate(test[['bin','phase','r']]))
        test['same_star_bin']=within(test[['bin','phase','r']]).by_bin
        test['source']=src
        test['scope']=np.select([test.r.between(lo,hi),test.bin.between(6,9)],['common','edge'],default='outside')
        frames.append(test)
        res={scope:describe(z,scope!='outside') for scope,z in test.groupby('scope')}
        held=test[test.scope=='common']
        res['omit_source']={}
        for name in sorted(set(a.orbit)):
            g,_=fit(a[a.orbit!=name])
            check=g(held[['bin','phase','r']]).assign(q50=held.q50,orbit=held.orbit)
            ok=check.by_bin.notna()
            rr={'cells':int(ok.sum())}
            if ok.all():
                loss=mse(check,['mean','by_bin']).mean()**.5
                rr['by_bin_minus_mean']=float(loss.by_bin-loss['mean'])
            res['omit_source'][name]=rr
        result['transfers'][src+'_to_'+dst]=res
        print(src,dst,res['common'])
    predictions=pd.concat(frames)
    assert len(predictions)==219
    predictions.to_csv(out/'pairs.csv',index=False,float_format='%.10f',lineterminator='\n')
    result['score_sha256']=digest(HERE/'score.py')
    (out/'summary.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf8')

if __name__=='__main__':
    p=ArgumentParser()
    p.add_argument('--out',type=Path,default=HERE/'results')
    main(p.parse_args().out)
