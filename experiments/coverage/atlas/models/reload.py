import sys,json,csv,hashlib
import numpy as np
from pathlib import Path
sys.path.insert(0,'lib')
import lightgbm as gb
import torch
torch.set_num_threads(2)
torch.use_deterministic_algorithms(True)
root=Path('private')
rows=[]
for r in csv.DictReader(open('splits.csv')):
 prefix=r['prefix'];k=r['task']
 with np.load(root/(prefix+'.npz')) as d:x,y,w,t=[d[s] for s in ['x','y','w','T']]
 for folder in ['gru','trees']:
  for f in sorted((root/folder).glob(prefix+'_*.npz')):
   meta=json.loads(f.with_suffix('.json').read_text())
   with np.load(f) as state:
    target=state['pred']
    if folder=='trees':
     model=gb.Booster(model_str=state['model'].item())
     output=model.predict(t,num_threads=2)
     if meta['model']=='delta':
      c=t[:,-(x.shape[1]//24)] if k!='D6' else t[:,0]
      base=np.where(np.isfinite(c),c,t[:,3] if k=='D6' else w@y)
      output+=base
     if k=='D6':output=np.maximum(0,output)
    else:
     def arrange(X):
      a=X.reshape(len(X),24,-1)
      if meta['model']=='coupled':
       speed,density,bz=[a[...,i] for i in (1,2,3)]
       a=np.dstack([a,speed*np.maximum(-bz,0),density*speed**2])
      return a
     a,b=arrange(x),arrange(t)
     z=(b-np.nanmean(a,(0,1)))/np.nanstd(a,(0,1))
     z=np.concatenate((np.nan_to_num(z),~np.isfinite(b)),axis=2)
     net=torch.nn.GRU(z.shape[2],32,batch_first=True)
     net.load_state_dict({n[4:]:torch.from_numpy(state[n]) for n in state.files if n.startswith('gru.')})
     with torch.no_grad():
      h=net(torch.tensor(z,dtype=torch.float32))[1][-1].numpy()
     center=w@y
     output=(h@state['out.weight'][0]+state['out.bias'][0]).astype('f8')*np.sqrt(w@(y-center)**2)+center
    delta=float(abs(target-output).max())
    assert delta<2e-4,(f,delta)
    rows.append(dict(fit=f.stem,max_error=delta,sha256=hashlib.sha256(f.read_bytes()).hexdigest()))
assert len(rows)==43,len(rows)
Path('reload.json').write_text(json.dumps(rows,indent=2))
print('reloaded',len(rows),'max error',max(r['max_error'] for r in rows))
