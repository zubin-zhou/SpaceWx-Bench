import sys,json,hashlib,csv,numpy as np
from pathlib import Path as P
st=P('proxy/study');b=P(__file__).resolve().parents[3]
sys.path.insert(0,str(b))
sys.path.insert(0,str(b/'analysis/warnings'))
import matched as m,paired as pair,wx_metrics as wx,recount as r
def dump(fn,obj):P(fn+'.json').write_text(json.dumps(obj,default=lambda x:x.tolist(),indent=1))
def write(fn,rows):
 with open(fn+'.csv','w',newline='') as fh:
  w=csv.DictWriter(fh,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
f=dict(np.load('kin.npz'));v=f['code']==1;te=f['code']==2
arms={};choices={}
sources = 'QA' if '--with-omni' in sys.argv else 'Q'
for arm in 'B'+sources:
 data=[]
 for s in [17,43,101]:
  tag='K'+arm+str(s);meta=json.loads(P(tag+'.json').read_bytes())
  assert m.sha(P(tag+'.npz'))==meta['data'] and m.sha(P(tag+'.pt'))==meta['weights']
  z=dict(np.load(tag+'.npz'));assert np.array_equal(z['ids'],f['ids']);data.append(z)
 pred=np.stack([d['pred'] for d in data]);opt=np.stack([d['options'] for d in data])
 vals=((pred.mean(0)[:,v]-f['v'])**2).mean(1)
 j=vals.argmin();choices[arm]=dict(scores=vals,epoch=[4,8,16][j])
 arms[arm]=[(pred[:,j].mean(0),opt[:,j].mean(0))]+list(zip(pred[:,j],opt[:,j]))
dump('kselection',choices);print(choices,flush=True)
z,_,_,rows,panels,_=m.load(study=st)
c=dict(np.load(st/'clock.npz'));assert np.array_equal(z['ids'],f['ids'])
assert len(set(f['ids']))==len(rows)==29868
truth={q['target_utc']:int(q['gfz']) for q in m.read('KP','verify')}
for p in panels[1:]:p.y=np.array([truth[t] for t in p.t])
valid=panels[0];neg=np.flatnonzero(valid.y==0);scores=[];events=[];ends=[];stats=[];calib=[]
def stress(p,L,R,src):
 # Date-weighted tables for the same dynamic program as the registered stress scorer.
 tagged=[];groups=list(pair.units(p,L,R))
 for hit,group in groups:
  orig=pair.units
  # use unmodified compile_changes for the pair in bulk below
  tagged.append((hit,p.t[group[0]]))
 import inspect
 text=inspect.getsource(pair.compile_changes).replace('compile_changes','dated').replace('changes.append((hit, ids, diff))','changes.append((hit, ids, diff, p.t[group[0]]))')
 env=dict(vars(pair));exec(text,env)
 changes=env['dated'](p,L,R)
 o1,o2=[pair.outcome(p,a) for a in [L,R]]
 days=np.unique(p.t.astype('U10'))
 spec=dict(files=len(p.files),gaps=list(map(int,p.gaps)),hits=[],hours=[])
 for hit,ids,tab,date in changes:
  spec['hits' if hit else 'hours'].append((date,ids,(tab if hit else -3*tab).tolist()))
 daily={k:[int((o2.hit-o1.hit)[p.t.astype('U10')==k].sum()),int((o2.false-o1.false)[p.t.astype('U10')==k].sum())] for k in days}
 dump('stress'+src+p.year,dict(daily=daily,spec=spec))
 for metric,hit,mult in [('H',True,1),('F',False,3)]:
  terms=[(True,i,t*mult) for h,i,t,d in changes if h==hit]
  for runs in (2,4):
   for side,dif,lost in pair.extrema(p,terms,runs,'H'):
    assert len(lost)<=len(p.files)//20 and sum(i in p.gaps or i-1 not in lost for i in lost)<=runs
    ee=[pair.outcome(p,a,lost) for a in (L,R)]
    def val(o):return int((o.hit if hit else o.false).sum())
    assert val(ee[1])-val(ee[0])==val(o2)-val(o1)+dif
    ends.append(dict(src=src,year=p.year,runs=runs,metric=metric,side=side,delta=val(ee[1])-val(ee[0]),B=val(ee[0]),H=val(ee[1]),files=' '.join(p.files[i] for i in lost)))
for src in sources:
 fb=np.load('ref'+src+'.npz')['fallback']
 for si,seed in enumerate(['ensemble',17,43,101]):
  both=[arms[arm][si] for arm in ('B',src)]
  for pct in ([5,1,2,10] if not si else [5]):
   q=[];tot=[];draws=[]
   for name,(pred,opt) in zip('BH',both):
    val=m.score_options(valid,opt,fb)[:,0].reshape(2,-1);cut=r.calibrate(val,valid.ties,neg,pct);q.append(cut)
    assert r.alert(val,valid.ties,cut)[:,neg].any(0).sum()==len(neg)*pct//100
    calib.append(dict(src=src,seed=seed,pct=pct,arm=name,q24=cut[0][0],tie24=cut[0][1],q48=cut[1][0],tie48=cut[1][1]))
    if pct==5:
     ds={}
     for h in (24,48):
      ix=np.flatnonzero(te&(c['h']==h));assert len(ix)==(4840 if h==24 else 4824)
      yy=np.array([truth[i] for i in c['target'][ix]])
      ds['dev'+str(h)]=float(np.mean((pred[ix]-yy)**2))
     print(src,seed,name,ds,flush=True)
    else:ds={'dev24':'','dev48':''}
    tot.append(ds)
   for p in panels[1:]:
    flags=[];ee=[];err=[]
    for j,((pred,opt),cut) in enumerate(zip(both,q)):
     pr=m.score_options(p,opt,fb)
     ii=p.loc[:,0]>=0
     np.testing.assert_allclose(pr[ii,0],pred[p.ix[ii]],atol=1e-6)
     flag=m.decisions(p,pr,cut);flags.append(flag)
     e=pair.outcome(p,flag);ee.append(e)
     e0=wx.detect(p.t,p.y,flag[:,0].reshape(2,-1),first=True)
     loss=((pr[:,0].reshape(2,-1)-p.y)**2).mean(0);err.append(loss)
     scores.append(dict(src=src,year=p.year,pct=pct,seed=seed,arm='BH'[j],hits=e.hit.sum(),false=e.false.sum(),onset_only=e0.hit.sum(),at48=(e.hours==48).sum(),brier=loss.mean(),dev24=tot[j]["dev24"],dev48=tot[j]["dev48"]))
    if not si and pct==5:
     for i in ee[0].onset:events.append(dict(src=src,onset=p.t[i],B=ee[0].hours[i],H=ee[1].hours[i]))
     stress(p,*flags,src)
     delta=np.stack([ee[1].hit-ee[0].hit,ee[1].false-ee[0].false,(err[1]-err[0])/4824],1)
     draws.append(wx.day_boot(p.t,seed=20261219+int(p.year))(delta));tot[0][p.year]=delta.sum(0)
   if not si and pct==5:
    bs=sum(draws);point=sum(tot[0][p.year] for p in panels[1:])
    res=dict(src=src,effect=point,ci=np.quantile(bs,[.025,.975],axis=0),p=(1+(np.abs(bs-bs.mean(0))>=abs(point)).sum(0))/3001)
    print(res);stats.append(res)
for k,items in [('scores',scores),('events',events),('endpoints',ends),('cut',calib)]:write('k'+k,items)
dump('kstats',stats)
assert len(events)==104*len(sources) and len(ends)==16*len(sources)
