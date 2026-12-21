import sys,os,time,copy,json,csv,hashlib
from pathlib import Path
import numpy as np
sys.path.insert(0,'lib')
def run_gru(x,y,w,V,Y,W,T,task,physics,seed,columns):
 import torch,torch.nn as nn
 torch.manual_seed(seed)
 torch.set_num_threads(3)
 torch.use_deterministic_algorithms(True)
 assert str(columns[0]).endswith('lag25') and str(columns[-1]).endswith('lag2')
 def shape(a):
  z=a.reshape(len(a),24,-1)
  if physics:
   assert task=='D2' and [c.split('_')[0] for c in columns[:5]]==['dst','speed','density','bz','field']
   v,n,bz=z[:,:,1],z[:,:,2],z[:,:,3]
   z=np.concatenate([z,(v*np.maximum(-bz,0))[...,None],(n*v*v)[...,None]],axis=2)
  return z
 u=shape(x)
 mu=np.nanmean(u,axis=(0,1));sd=np.nanstd(u,axis=(0,1))
 def convert(a):
  z=shape(a); m=np.isfinite(z)
  inp=np.concatenate([np.where(m,(z-mu)/np.maximum(sd,1e-8),0),~m],axis=2)
  return torch.tensor(inp,dtype=torch.float32)
 train,valid,test=map(convert,[x,V,T])
 center=w@y;scale=np.sqrt(w@(y-center)**2)
 val=torch.tensor((y-center)/scale,dtype=torch.float32)
 weights=torch.tensor(w*len(y),dtype=torch.float32)
 class GRU(nn.Module):
  def __init__(self):
   super().__init__()
   self.gru=nn.GRU(train.shape[2],32,batch_first=True)
   self.out=nn.Linear(32,1)
  def forward(self,u):
   return self.out(self.gru(u)[1][-1]).squeeze(1)
 model=GRU()
 opt=torch.optim.AdamW(model.parameters(),lr=.003,weight_decay=.01)
 @torch.no_grad()
 def pred(a):
  model.eval()
  return np.concatenate([model(i).numpy().astype('f8') for i in a.split(1024)])*scale+center
 best=1e30;track=[]
 for epoch in range(1,13):
  model.train()
  for i in torch.randperm(len(y)).split(512 if task=='D2' else 64):
   err=model(train[i])-val[i]
   loss=(err.square()*weights[i]).mean()
   opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True);opt.step()
  if epoch in [4,8,12]:
   score=float(W@(pred(valid)-Y)**2);track.append([epoch,score])
   if score<best:best=score;state=copy.deepcopy(model.state_dict());pick=epoch
 model.load_state_dict(state)
 return pred(test),pick,best,track,{k:v.numpy() for k,v in state.items()}
def trees(x,y,w,V,Y,W,T,task,**kw):
 import lightgbm as lgb
 binary=task in ['D4','D5','KP']
 params=dict(objective='binary' if binary else 'regression',learning_rate=.05,verbosity=-1,num_threads=3,seed=17,deterministic=True,force_col_wise=True,min_data_in_leaf=5 if task=='D3' else 20)
 track=[];best=1e30
 for leaves in [7,15,31]:
  f=lgb.train(dict(params,num_leaves=leaves),lgb.Dataset(x,y,weight=w*len(y)),num_boost_round=120)
  z=f.predict(V,num_threads=3)
  sc=float(W@(np.abs(z-Y) if task=='D6' else (z-Y)**2))
  track.append([leaves,sc])
  if sc<best:best=sc;pick=leaves;model=f
 p=model.predict(T,num_threads=3)
 return np.maximum(0,p) if task=='D6' else p,pick,best,track,{'model':model.model_to_string()}
def main(kind):
 dest=Path('private')/kind;dest.mkdir(exist_ok=True)
 for r in csv.DictReader(open('splits.csv')):
  k=r['task'];key=r['prefix']
  if kind=='gru' and k not in ['D1','D2']:continue
  job=[('lightgbm',17)] if kind=='trees' else [(model,seed) for seed in (17,43) for model in (['gru','coupled'] if k=='D2' else ['gru'])]
  for label,seed in job:
   target=dest/(key+'_'+label+'_'+str(seed))
   if target.with_suffix('.json').exists():continue
   tic=time.time()
   with np.load('private/'+key+'.npz') as data:
    args={n:data[n] for n in data.files if n!='reference'}
   z,pick,loss,track,state=(trees if kind=='trees' else run_gru)(**args,task=k,physics=label=='coupled',seed=seed)
   assert len(z)==int(r['test']) and np.isfinite(z).all() and np.isfinite(loss)
   np.savez(target,pred=z,**state)
   record=dict(task=k,fold=r['fold'],model=label,seed=seed,pick=pick,valid=loss,path=target.name,seconds=round(time.time()-tic,3),sha=hashlib.sha256(z.tobytes()).hexdigest(),candidates=json.dumps(track))
   target.with_suffix('.json').write_text(json.dumps(record))
   print(target,record['seconds'],flush=True)
if __name__=='__main__':main(sys.argv[1])
