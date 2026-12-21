from prepare import *
from compare import aggregate
import hashlib
def read(f):return list(csv.DictReader(open(f,encoding='utf8')))
P=Path('private')
selected=[];all_scores=[];coupling=[]
reg=read(repo/'experiments/resource/development.csv')
meta=read('splits.csv')
def getpred(s,name,seed):
 folder=P/('trees' if name in ['lightgbm','delta'] else 'gru')
 path=folder/(s.task+'_'+s.fold+'_'+name+'_'+str(seed))
 spec=json.loads(path.with_suffix('.json').read_bytes())
 z=np.load(path.with_suffix('.npz'))['pred']
 assert hashlib.sha256(z.tobytes()).hexdigest()==spec['sha']
 assert min(json.loads(spec['candidates']),key=lambda item:item[1])==[spec['pick'],spec['valid']]
 selected.append(spec)
 return z
for k in ['D1','D2','D3','D4','D5','D6','KP']:
 ds,parts=get(k);key='D7' if k=='KP' else k
 refs=[r for r in reg if r['task']==key]
 preds={'classic':np.concatenate([np.load(P/(k+'_'+s.fold+'.npz'))['reference'] for s in parts])[None]}
 for group in ['lightgbm']+(['delta'] if k in SCALAR or k=='D6' else [])+(['gru'] if k in ['D1','D2'] and not 'trees' in sys.argv else [])+(['coupled'] if k=='D2' and not 'trees' in sys.argv else []):
  preds[group]=np.stack([np.concatenate([getpred(s,group,seed) for s in parts]) for seed in ([17] if group in ['lightgbm','delta'] else [17,43])])
 panels0=panels(k,ds,parts)
 for panel,rows in panels0.items():
  r,=[v for v in refs if v['panel']==panel]
  for v in aggregate(k,rows,preds):
   if v['span_days'] not in [0,28]:continue
   if v['model']=='classic':
    assert abs(v['loss']-float(r['ridge']))<1e-8,(k,panel,v['loss'],r['ridge'])
    continue
   main=(k in SCALAR or k=='D6' or (k=='D4' and panel.endswith('/header/2/gfz')) or (k=='D5' and panel.endswith('/header/2/edited')) or (k=='KP' and panel.endswith('/header/24/gfz')))
   all_scores.append(dict(task=key,panel=panel,main=int(main),ridge=r['ridge'],**v))
  if 'coupled' in preds:
   ids,y=zip(*[(i,float(y)) for i,u,g,y in rows if y!=''])
   # Paired, same dates and seeds. Average seed RMSE differences after resampling.
   day=np.array([u[:10] for i,u,g,y in rows if y!=''],dtype='datetime64[D]')
   from compare import clusters
   idx=clusters(day,None,28).ravel();yr=day.astype('datetime64[Y]').astype(int)
   rng=np.random.default_rng(20261245);draws=np.zeros((2000,idx.max()+1))
   for a in np.unique(yr):
    ix=np.unique(idx[yr==a]);draws[:,ix]=rng.multinomial(len(ix),[1/len(ix)]*len(ix),size=2000)
   def loss(j):
    e=(preds[j][:,ids]-np.array(y))**2
    per=np.stack([np.bincount(idx,weights=a) for a in e],1)
    return np.sqrt(e.mean(1)).mean(),np.sqrt((draws@per)/(draws@np.bincount(idx))[:,None]).mean(1)
   a,u=loss('coupled');b,v=loss('gru')
   lo,hi=np.quantile(u-v,[.025,.975])
   coupling.append(dict(task=k,coupled=a,plain=b,difference=a-b,lo=lo,hi=hi))
   for fold in parts:
    first=sum(len(part.test) for part in parts if part.fold<fold.fold);take=slice(first,first+len(fold.test))
    vals={m:np.sqrt(((preds[m][:,take]-np.array(y)[take])**2).mean(1)).mean() for m in preds}
    coupling.append(dict(task=fold.fold,coupled=vals['coupled'],plain=vals['gru'],difference=vals['coupled']-vals['gru'],lo='',hi=''))
 print(key,len(panels0),flush=True)
prefix='pilot_' if 'trees' in sys.argv else ''
write(prefix+'scores.csv',all_scores);write(prefix+'settings.csv',selected)
if coupling:write('coupling.csv',coupling)
