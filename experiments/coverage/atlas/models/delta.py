from fit import *
sys.path.insert(0,'lib')
import lightgbm as lgb
for r in csv.DictReader(open('splits.csv')):
 k=r['task']
 if k not in ['D1','D2','D3','D6']:continue
 tic=time.time()
 key=r['prefix']
 with np.load('private/'+key+'.npz') as data:
  x,y,w,V,Y,W,T=[data[j] for j in ['x','y','w','V','Y','W','T']]
 def offset(x):
  if k=='D6':return np.where(np.isfinite(x[:,0]),x[:,0],x[:,3])
  a=x[:,-(x.shape[1]//24)]
  return np.where(np.isfinite(a),a,w@y)
 def forecast(model,z):
  pred=offset(z)+model.predict(z,num_threads=3)
  return np.maximum(pred,0) if k=='D6' else pred
 best=1e30;track=[]
 for leaves in [7,15,31]:
  params=dict(objective='regression',learning_rate=.05,verbosity=-1,num_threads=3,seed=17,deterministic=True,force_col_wise=True,min_data_in_leaf=5 if k=='D3' else 20,num_leaves=leaves)
  f=lgb.train(params,lgb.Dataset(x,y-offset(x),weight=w*len(y)),num_boost_round=120)
  v=forecast(f,V)
  sc=float(W@(np.abs(v-Y) if k=='D6' else (v-Y)**2))
  track.append([leaves,sc])
  if sc<best:best=sc;pick=leaves;model=f
 pred=forecast(model,T)
 target=Path('private/trees')/(key+'_delta_17')
 np.savez(target,pred=pred,model=model.model_to_string())
 record=dict(task=k,fold=r['fold'],model='delta',seed=17,pick=pick,valid=best,path=target.name,seconds=round(time.time()-tic,3),sha=hashlib.sha256(pred.tobytes()).hexdigest(),candidates=json.dumps(track))
 target.with_suffix('.json').write_text(json.dumps(record))
 print(key,flush=True)
