from pathlib import Path
import sys,os,types,csv
E=Path(os.environ['REP'])/'experiments'
sys.path[:0]=[str(E.parent),str(E/'neural'),str(E/'validation')]
import numpy as np
from models import candidates,torch
from radio import stats
torch.set_num_threads(1)
torch.use_deterministic_algorithms(True)
with np.load('private/flare.npz') as d:
 X=d['x'];y=d['y'].astype(float);O=d['official'];T=d['query'];dates=d['dates'];empty=d['empty']
class Train:
 def __init__(self):self.x=X;self.y=y;self.weight=np.ones(len(y))/len(y)
 def __len__(self):return len(y)
preds={}
for seed in (17,43,101):
 for e,f in candidates('D5','mlp',Train(),seed):
  a=f(types.SimpleNamespace(x=T))
  a[empty]=y.mean()
  preds[seed,int(e)]=a
np.savez('private/flare_sealed.npz',**{str(k):v for k,v in preds.items()})
actual=np.load('private/truth.npy')
out=[]
for period in ['2024','2025','2026','later']:
 ix=np.array([d.startswith(period) if period!='later' else d[:4]>'2024' for d in dates])
 for j,v in list(preds.items())+[('mean',np.mean(list(preds.values()),0))]:
  a,b=[((z.reshape(-1,3)-actual[:,None])**2).mean(1) for z in [v,O]]
  for kind,mask in [('all',ix),('positive',ix&(actual==1)),('negative',ix&(actual==0))]:
   rec=list(stats(kind,dates[mask],(a-b)[mask]))[1]
   assert rec['lag']==27
   out.append(dict(period=period,fit=str(j),days_used=mask.sum(),model=a[mask].mean(),latest=b[mask].mean(),**rec))
with open('flare.csv','w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(out[0]),lineterminator='\n');w.writeheader();w.writerows(out)
