"""Fit the preregistered mask-only ablation with a separate output directory."""
import sys,json
from pathlib import Path
import numpy as np
from storm import YEARS, SEEDS, sha, array_id, fold, encode, negative_tests, require
from fit import neural,write
from route_fit import expose

def mask(v,mu,sd):
    z,state=expose(v,mu,sd)
    z[:,-1,0]=0
    a,s=encode(v,'S',mu,sd)
    a[:,-1,[5,10]]=1
    require(np.array_equal(z,a) and np.array_equal(s,state),'only two bits change')
    return z,state

def run(cache,source,out,device,bus,probe=False):
    negative_tests()
    fit=neural(device,bus)
    out.mkdir(exist_ok=True)
    code={p.name:sha(p) for p in Path('.').iterdir() if p.suffix in ('.py','.md','.json')}
    for yr in YEARS:
        train,y,test=fold(cache,yr)
        mu,sd=np.nanmean(train,(0,1)),np.nanstd(train,(0,1))
        y[:,:2]=(y[:,:2]-y[:,:2].mean(0))/y[:,:2].std(0)
        x,tx=(mask(v,mu,sd) for v in (train,test))
        if probe:
            import torch
            require(torch.cuda.mem_get_info()[0]>4e9 and np.isfinite(x[0]).all(),'resource/inputs')
            t=torch.as_tensor(x[0][:32],device=device)
            require(torch.isfinite((t.transpose(1,2)@t).sum()).item(),'matrix')
            print(yr,train.shape,test.shape,torch.cuda.mem_get_info())
            return
        for s in SEEDS:
            old=json.loads((source/f'{yr}_tcn_L_{s}.json').read_bytes())
            path=out/f'{yr}_tcn_M_{s}.npz'
            rec=path.with_suffix('.json')
            if rec.exists():
                d=json.loads(rec.read_bytes())
                require(d['code']==code and d['bundle']==sha(path),'resume mismatch')
                continue
            p,w,d=fit(x,y,tx,s)
            require(p.shape==(len(test),3) and ((p>=0)&(p<=1)).all(),'predictions')
            require(d['steps']==384 and d['parameters']==19769 and all(d[k]==old[k] for k in ('parameters','steps','orders')),'training mismatch')
            write(path,dict(p=p,**w))
            d.update(year=yr,seed=s,view='M',code=code,bundle=sha(path),predictions=array_id(p))
            rec.open('x').write(json.dumps(d,allow_nan=False,sort_keys=True))
            print(path,d['steps'],d['losses'][-1],d['predictions'],flush=True)

if __name__=='__main__':
    run(*map(Path,sys.argv[1:4]),sys.argv[4],None if sys.argv[5]=='-' else sys.argv[5],len(sys.argv)>6)
