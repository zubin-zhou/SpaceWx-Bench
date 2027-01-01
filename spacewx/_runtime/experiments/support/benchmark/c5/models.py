"""Fit on source only; inference has no verification label or availability field."""
import os
os.environ.update(OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",OMP_NUM_THREADS="1",
                  HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",CUDA_VISIBLE_DEVICES="")
import argparse, hashlib, importlib.metadata, json, sys, tempfile, zipfile
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from torch import nn
from sklearn.ensemble import RandomForestRegressor,HistGradientBoostingRegressor

HERE=Path(__file__).resolve().parent
DIRECTIONS=[('psp','solo'),('solo','psp')]
H=pd.Timedelta(hours=1)
def sha(f): return hashlib.sha256(f.read_bytes()).hexdigest()
def need(ok,msg):
    if not ok:raise ValueError(msg)
def checked(f,h):
    need(sha(f)==h, f'Unexpected version: {f.name}')
def prepare(c5,data,out):
    checked(c5/'build.py','1d1a1e53a39da5f657720bfcd49c94c3575992c38d32325a1b822e2465348fed')
    checked(out/'daily_roster.csv','23706b494d62ed3fa07732917763151ce2d57493fde9adb4fdae8f890272217d')
    sys.path.insert(0,str(c5.resolve()))
    import build
    table=pd.read_csv(out/'daily_roster.csv',usecols=['mission','orbit','issue','target','state','split','last_bin','hours'])
    table=table[table.state=='ready'].copy()
    receipt=json.loads((c5/'results/receipts.json').read_bytes())['files']
    for role,item in receipt.items():
        if 'annual' in role:checked(data/item['file'],item['sha256'])
    result={}
    for m in ['psp','solo']:
        obs,_=build.prepare(data,m)
        for split in ['train','test']:
            t=table[(table.mission==m)&(table.split==split)].reset_index(drop=True)
            i=pd.DatetimeIndex(pd.to_datetime(t.issue,utc=True))
            end=pd.DatetimeIndex(pd.to_datetime(t.target,utc=True))
            last=pd.DatetimeIndex(pd.to_datetime(t.last_bin,utc=True))
            need(i.is_unique and (end-i==24*H).all() and (i-last==2*H).all(),'clock')
            need((i.hour==0).all() and ((end+H<=build.CUT).all() if split=='train' else (i-25*H>=build.CUT).all()),'split')
            x=np.stack([obs.vr.reindex(i-k*H).to_numpy() for k in range(25,1,-1)],axis=1)
            need(np.isfinite(x[:,-1]).all() and (np.isfinite(x).sum(axis=1)==t.hours).all(),'history')
            need((obs.orbit.reindex(last).to_numpy()==t.orbit).all(),'orbit')
            if split=='train':
                y=obs.vr.reindex(end).to_numpy()
                use=np.isfinite(y)
                result[m,split]=t.loc[use].reset_index(drop=True),x[use],y[use]
            else:result[m,split]=t,x,None
    return result

def stats(x):
    return np.stack((x[:,-1],np.nanmean(x[:,-6:],1),np.nanmean(x,1),np.nanstd(x,1)),axis=1)

def gru(x,y,w,z,seed):
    torch.manual_seed(seed)
    rate=np.isfinite(x).sum(axis=1)
    mu=np.dot(np.nanmean(x,axis=1),w)
    sigma=np.sqrt(np.dot(np.nansum((x-mu)**2,axis=1)/rate,w))
    ym=np.dot(w,y)
    ys=np.sqrt(np.dot(w,(y-ym)**2))
    def inputs(values):
        scaled=np.nan_to_num((values-mu)/sigma,nan=0.)
        return torch.tensor(np.stack([scaled,np.isfinite(values)],2),dtype=torch.float32)
    train,held=inputs(x),inputs(z)
    truth=torch.tensor((y-ym)/ys,dtype=torch.float32)
    weight=torch.tensor(w,dtype=torch.float32)
    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.rec=nn.GRU(2,24,batch_first=True)
            self.head=nn.Linear(24,1)
        def forward(self,t):
            return self.head(self.rec(t)[1][-1]).ravel()
    net=Net()
    optimizer=torch.optim.AdamW(net.parameters(),lr=.002,weight_decay=.001)
    for step in range(256):
        optimizer.zero_grad(set_to_none=True)
        loss=torch.sum(weight*(net(train)-truth)**2)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
        optimizer.step()
    net.eval()
    with torch.inference_mode():
        pred=net(held).numpy().astype(float)*ys+ym
    return pred,dict(weighted_mse_scaled=loss.item(),parameters=sum(p.numel() for p in net.parameters()))

LOCK={
 'chronos_public/chronos_forecasting-2.3.2-py3-none-any.whl':'0f0d9a1972f252d6cf584b9fa749bd1b389b3c1cf05a889c4130cb10652c2117',
 'chronos_public/einops-0.8.2-py3-none-any.whl':'54058201ac7087911181bfec4af6091bb59380360f069276601256a76af08193',
 'chronos_public/config.json':'278f0086733031635fb1c861cb01c1bad6477420c7fcb19381a2993e335785e0',
 'chronos_public/model.safetensors':'75068728d376d2bec670379eeef4bfb4d24c0cfe24d957451f8d19b447030a32',
 'chronos2_public/config.json':'ef1143bfdc9c0376d9a056eefca46cb4b1ec3d0ffacd541ff56feb40fb708031',
 'chronos2_public/model.safetensors':'ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42'}
REV={'chronos_public':['amazon/chronos-bolt-tiny','a0e552de83495b5c28c14c71c374f3e33280b340'],
     'chronos2_public':['amazon/chronos-2','29ec3766d36d6f73f0696f85560a422f50e8498c']}
def chronos(path,mode,panels):
    name='chronos_public' if mode=='bolt' else 'chronos2_public'
    hashes={k:v for k,v in LOCK.items() if k.startswith(name+'/') or k.endswith('.whl')}
    for f,h in hashes.items():checked(path/f,h)
    with tempfile.TemporaryDirectory() as tmp:
        for f in hashes:
            if f.endswith('.whl'):
                with zipfile.ZipFile(path/f) as z:z.extractall(tmp)
        sys.path.insert(0,tmp)
        from chronos import Chronos2Pipeline,BaseChronosPipeline
        cls=BaseChronosPipeline if mode=='bolt' else Chronos2Pipeline
        pipe=cls.from_pretrained(str((path/name).resolve()),device_map='cpu',dtype=torch.float32,local_files_only=True)
        def estimate(values):
            context=torch.tensor(values,dtype=torch.float32)
            with torch.inference_mode():
                if mode=='bolt':
                    res,_=pipe.predict_quantiles(context,prediction_length=26,quantile_levels=[.5])
                    need(tuple(res.shape)==(len(context),26,1),'bad Bolt shape')
                    return res[:,25,0].cpu().numpy()
                res,_=pipe.predict_quantiles(context[:,None,:],prediction_length=26,quantile_levels=[.5],
                        batch_size=64,cross_learning=False)
                need(len(res)==len(context) and all(tuple(row.shape)==(1,26,1) for row in res),'bad Chronos-2 shape')
                return np.array([v[0,25,0].item() for v in res])
        outputs=[]
        errors={}
        for src,dst in DIRECTIONS:
            table,x,_=panels[dst,'test']
            pred=np.concatenate([estimate(x[j:j+64]) for j in range(0,len(x),64)])
            need(np.isfinite(pred).all(),'nonfinite')
            error=[]
            for masked in [False,True]:
                subset=np.where(np.isnan(x).any(1)==masked)[0]
                for j in (subset[0],subset[-1]):
                    error.append(abs(float(estimate(x[j:j+1])[0])-float(pred[j])))
            need(max(error)<.01,'inference grouped across origins')
            errors[dst]=error
            outputs.append(table[['mission','issue','target']].assign(**{mode:pred.astype(float)}))
    return outputs,{'weights':hashes,'version':REV[name],'single_vs_batch_abs_errors':errors,
                 'horizon_steps':26,'cross_learning':False,'point':'p50'}

def supervised(panels):
    outputs=[]
    info={}
    for src,dst in DIRECTIONS:
        t,x,y=panels[src,'train']
        u,z,_=panels[dst,'test']
        need((len(t),len(u))==((119,443) if src=='psp' else (84,268)),'counts')
        w=1/t.groupby('orbit').orbit.transform('size').to_numpy()
        w/=w.sum()
        X,Z=stats(x),stats(z)
        q=u[['mission','issue','target']].copy()
        info[src]={'days':len(y),'orbits':sorted(set(t.orbit)),'last_target':t.target.max()}
        for key,model in [
            ('forest',RandomForestRegressor(n_estimators=300,min_samples_leaf=5,max_features=1.,n_jobs=1,random_state=0)),
            ('hgb',HistGradientBoostingRegressor(max_iter=60,max_leaf_nodes=7,learning_rate=.05,
                  min_samples_leaf=10,l2_regularization=1.,early_stopping=False,random_state=0))]:
            model.fit(X,y,sample_weight=w*len(w))
            q[key]=model.predict(Z)
        for seed in [0,1]:
            k='gru'+str(seed)
            q[k],info[src][k]=gru(x,y,w,z,seed)
        q['gru']=(q.gru0+q.gru1)/2
        outputs.append(q)
    return outputs,info

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['small','bolt','chronos2'])
    parser.add_argument('--c5',required=True,type=Path)
    parser.add_argument('--data',type=Path)
    parser.add_argument('--panel',type=Path)
    parser.add_argument('--weights',type=Path,default=HERE/'weights')
    parser.add_argument('--out',type=Path,default=HERE/'results')
    args=parser.parse_args()
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    args.out.mkdir(exist_ok=True,parents=True)
    panels=prepare(args.c5,args.data or args.c5/'public_input',args.panel or args.c5/'results')
    meth=args.mode
    rows,meta=supervised(panels) if meth=='small' else chronos(args.weights,meth,panels)
    frame=pd.concat(rows,ignore_index=True)
    need(len(frame)==711 and np.isfinite(frame.iloc[:,3:].to_numpy()).all(),'missing')
    f=args.out/(meth+'.csv')
    frame.to_csv(f,index=False,lineterminator='\n',float_format='%.10f')
    meta.update(protocol=sha(HERE/'protocol.md'),code=sha(Path(__file__)),prediction_sha256=sha(f),n=len(frame),
       packages={m:importlib.metadata.version(m) for m in ['torch','numpy','pandas','scipy','scikit-learn','transformers','accelerate','safetensors']},
       inputs={m:hashlib.sha256(panels[m,'test'][1].astype('<f8').tobytes()).hexdigest() for m in ['psp','solo']})
    (args.out/(meth+'.json')).write_text(json.dumps(meta,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(meth,len(frame),sha(f),flush=True)
if __name__=='__main__':main()
