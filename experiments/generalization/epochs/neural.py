"""Nine outcomes, a common training guard and fixed information ablations. No score access."""
import argparse
import ctypes
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time

import numpy as np
import torch
from torch import nn
import torch.nn.functional as F

from fit import (HERE,TASKS,K,archives,digest,grid,hash_array,hour,label,prior,require,stamp)

DESIGN='a019c43cf6f82fe6e864cb3c1e5361a90adb71ce7ab75a806eab2b17a4555340'
METHODS=('conv24','conv72','convDst','convSW','convMask','convLate','patch24','patch72')
SEEDS=(11,37,71)
HORIZONS=tuple((task,k) for task in TASKS for k in K)
WIDTH=32
BATCH=512
EPOCHS=16


class TemporalBlock(nn.Module):
    """Three-tap dilated causal convolution written as a batched linear map."""
    def __init__(self,dilation):
        super().__init__()
        self.d=dilation
        self.map=nn.Linear(3*WIDTH,WIDTH)
        self.norm=nn.LayerNorm(WIDTH)

    def forward(self,x):
        z=self.norm(x)
        left=[F.pad(z[:,:-k],(0,0,k,0)) for k in [2*self.d,self.d]]
        return x+F.gelu(self.map(torch.cat(left+[z],dim=-1)))


class Attention(nn.Module):
    """Full attention inside the already observed history. No target tokens."""
    def __init__(self):
        super().__init__()
        self.norm=nn.LayerNorm(WIDTH)
        self.qkv=nn.Linear(WIDTH,3*WIDTH)
        self.out=nn.Linear(WIDTH,WIDTH)
        self.ff=nn.Sequential(nn.LayerNorm(WIDTH),nn.Linear(WIDTH,2*WIDTH),
                              nn.GELU(),nn.Linear(2*WIDTH,WIDTH))

    def forward(self,x):
        b,t,c=x.shape
        q,k,v=self.qkv(self.norm(x)).reshape(b,t,3,4,c//4).permute(2,0,3,1,4).unbind()
        weights=torch.softmax((q@k.transpose(-1,-2))/math.sqrt(c//4),dim=-1)
        result=(weights@v).transpose(1,2).reshape(b,t,c)
        z=x+self.out(result)
        return z+self.ff(z)


class Forecast(nn.Module):
    def __init__(self,patch):
        super().__init__()
        self.patch=patch
        if patch:
            self.embed=nn.Linear(30,WIDTH)
            self.position=nn.Parameter(torch.randn(1,24,WIDTH)*.02)
            self.blocks=nn.Sequential(Attention(),Attention())
        else:
            self.embed=nn.Linear(10,WIDTH)
            self.blocks=nn.Sequential(*(TemporalBlock(d) for d in (1,2,4,8,16,32)))
        self.head=nn.Sequential(nn.LayerNorm(WIDTH),nn.Linear(WIDTH,9))

    def forward(self,x):
        z=self.embed(x.reshape(len(x),24,30))+self.position if self.patch else self.embed(x)
        return self.head(self.blocks(z)[:,-1])


def panel(values,t,method):
    """Only index the issue's own lagged inputs, oldest to newest."""
    ix=t[:,None]-np.arange(73,1,-1)
    require(ix.min()>=0 and ix.max()<len(values),'Feature range')
    x=values[ix]
    if method.endswith('24'):
        x[:,:-24]=np.nan
    elif method=='convDst':
        x[:,:,1:]=np.nan
    elif method=='convSW':
        x[:,:,0]=np.nan
    elif method=='convLate':
        x[:,-5:]=np.nan
    return x


def normalize(x,z,method):
    mean=np.zeros(5)
    scale=np.ones(5)
    for c in range(5):
        v=x[:,:,c]
        v=v[np.isfinite(v)]
        if len(v) and method!='convMask':
            mean[c],scale[c]=v.mean(),v.std()
            require(scale[c]>0,'Fixed input channel')
    def encode(a):
        keep=np.isfinite(a)
        values=np.zeros_like(a) if method=='convMask' else np.where(keep,(a-mean)/scale,0.)
        return np.concatenate((values,keep),axis=2).astype('<f4')
    return encode(x),encode(z),mean,scale


def prepare(era,year,method,source):
    first,data,kp=source
    cutoff=hour(year-1,12,5)
    train=np.arange(hour(year-11),cutoff-76,3,dtype=np.int64)
    test=grid(era,year,'entry',24)
    require(train[-1]+76<cutoff<test[0],'Joint clock')
    x=panel(data[:cutoff-first],train-first,method)
    z=panel(data[:test[-1]-first-1],test-first,method)
    targets=np.stack([label(task,train-first,k,data[:cutoff-first,0],kp[:cutoff-first])
                      for task,k in HORIZONS],axis=1)
    allowed=np.column_stack([np.isin(test,grid(era,year,task,k)) for task,k in HORIZONS])
    require(np.all(allowed.any(axis=1)),'Unscheduled issue')
    tx,tz,mean,scale=normalize(x,z,method)
    center=targets[:,:6].mean(axis=0)
    spread=targets[:,:6].std(axis=0)
    y=targets.copy()
    y[:,:6]=(y[:,:6]-center)/spread
    meta=dict(era=era,year=year,method=method,first=stamp(train[0]),last=stamp(train[-1]),
              available=stamp(train[-1]+76),cutoff=stamp(cutoff),first_issue=stamp(test[0]),
              last_issue=stamp(test[-1]),fit=len(train),test=len(test),targets=int(allowed.sum()),
              times=hash_array(train,'<i8'),issues=hash_array(test,'<i8'),
              x=hash_array(x),z=hash_array(z),y=hash_array(targets),
              encoded=hash_array(tx,'<f4'),input_mean=mean.tolist(),input_scale=scale.tolist(),
              output_mean=center.tolist(),output_scale=spread.tolist())
    return tx,y.astype('<f4'),tz,center,spread,allowed,meta


def objective(p,y):
    return (2*F.mse_loss(p[:,:6],y[:,:6])+F.binary_cross_entropy_with_logits(p[:,6:],y[:,6:]))/3


def make_device(name,pci):
    if name=='cpu':
        require(pci is None,'PCI applies to accelerator jobs only')
        return torch.device(name)
    require(torch.cuda.is_available() and torch.cuda.device_count()==1,'Expose exactly one device')
    if pci:
        require(torch.version.hip,'PCI cross-check expects HIP')
        hip=ctypes.CDLL('libamdhip64.so')
        buf=ctypes.create_string_buffer(32)
        require(hip.hipDeviceGetPCIBusId(buf,32,0)==0 and buf.value.decode().lower()==pci.lower(),
                'Incorrect physical accelerator')
    return torch.device('cuda:0')


def optimize(method,seed,device,prepared,checkpoint,smoke=False):
    x,y,z,center,spread,allow,info=prepared
    torch.manual_seed(seed)
    random=np.random.default_rng(seed)
    model=Forecast(method.startswith('patch')).to(device)
    param=sum(p.numel() for p in model.parameters())
    opt=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.01,foreach=True)
    schedule=torch.optim.lr_scheduler.CosineAnnealingLR(opt,T_max=EPOCHS,eta_min=.00005)
    xt,yt,zt=(torch.as_tensor(a,device=device) for a in (x,y,z))
    costs=[]
    n=0
    for _ in range(1 if smoke else EPOCHS):
        total=0.
        order=torch.as_tensor(random.permutation(len(x)),device=device)
        for subset in order.split(BATCH):
            opt.zero_grad(set_to_none=True)
            forecast=model(xt.index_select(0,subset))
            loss=objective(forecast,yt.index_select(0,subset))
            loss.backward()
            opt.step()
            total=total+loss.detach()*len(subset)
            n+=1
        schedule.step()
        costs.append(float(total)/len(x))
        require(math.isfinite(costs[-1]),'Nonfinite loss')
    model.eval()
    with torch.inference_mode():
        def predict():
            pred=torch.cat([model(a) for a in zt.split(BATCH)],dim=0)
            pred[:,6:]=torch.sigmoid(pred[:,6:])
            pred=pred.cpu().double().numpy()
            pred[:,:6]=pred[:,:6]*spread+center
            return pred.astype('<f4')
        pred=predict()
        require(np.isfinite(pred).all(),'Invalid prediction')
        if checkpoint:
            torch.save({k:v.cpu() for k,v in model.state_dict().items()},checkpoint)
            model.load_state_dict(torch.load(checkpoint,weights_only=True,map_location='cpu'))
            require(np.allclose(pred,predict(),rtol=1.e-5,atol=1.e-5),'Checkpoint reload')
    pred[~allow]=np.nan
    return pred,dict(**info,seed=seed,steps=n,epochs=len(costs),parameters=param,fit_losses=costs)


def persist(folder,method,seed,device,prepared):
    receipt=folder/'receipt.json'
    forecast=folder/'predictions.npy'
    ckpt=folder/'weights.pt'
    if receipt.is_file():
        status=json.loads(receipt.read_bytes())
        expected=dict(**prepared[-1],seed=seed,epochs=EPOCHS,design=DESIGN,code=digest(Path(__file__)))
        require(all(status.get(k)==v for k,v in expected.items()) and
                digest(forecast)==status['prediction'] and digest(ckpt)==status['checkpoint'],
                'Cannot resume from mismatched forecast or fit')
        return
    folder.mkdir(exist_ok=True,parents=True)
    tic=time.monotonic()
    pred,record=optimize(method,seed,device,prepared,ckpt)
    np.save(forecast,pred,allow_pickle=False)
    record.update(design=DESIGN,code=digest(Path(__file__)),prediction=digest(forecast),
                  checkpoint=digest(ckpt),torch=str(torch.__version__),numpy=np.__version__)
    tmp=receipt.with_suffix('.tmp')
    tmp.write_bytes((json.dumps(record,indent=1,allow_nan=False)+'\n').encode())
    tmp.replace(receipt)
    print(record['era'],record['year'],method,seed,record['steps'],round(time.monotonic()-tic,2),
          'seconds',int(torch.cuda.max_memory_allocated()/2**20) if device.type=='cuda' else 0,'MiB',flush=True)


def main(a):
    require(digest(HERE/'neural.md')==DESIGN,'Neural protocol')
    torch.set_num_threads(1)
    device=make_device(a.device,a.pci)
    print(sys.version.split()[0],torch.__version__,torch.version.hip,device,flush=True)
    for era in a.era:
        source=archives(a,era)
        first,end=prior.BENCH[era]
        years=a.year or list(range(first,end+1))
        for year in years:
            require(first<=year<=end,'Invalid test year')
            for method in a.method:
                data=prepare(era,year,method,source)
                if a.smoke:
                    short=tuple(v[:1024] if i in [0,1,2,5] else v for i,v in enumerate(data))
                    pred,meta=optimize(method,11,device,short,None,True)
                    print('Sanity',method,pred.shape,meta['steps'],meta['parameters'],flush=True)
                    continue
                for seed in a.seed:
                    d=a.out/era/str(year)/method/str(seed)
                    persist(d,method,seed,device,data)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ['cache','history','recent','out']:
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--era',choices=tuple(prior.BENCH),nargs='+',default=list(prior.BENCH))
    p.add_argument('--year',type=int,nargs='+')
    p.add_argument('--method',choices=METHODS,nargs='+',default=METHODS)
    p.add_argument('--seed',choices=SEEDS,nargs='+',type=int,default=SEEDS)
    p.add_argument('--smoke',action='store_true')
    p.add_argument('--device',choices=['cpu','cuda'],default='cpu',help='PyTorch uses cuda for ROCm too')
    p.add_argument('--pci',help='Verify the accelerator PCI ID (HIP runtimes)')
    main(p.parse_args())
