import os,sys,hashlib,time,ctypes as ct,json,copy,random
from pathlib import Path as P
import torch,numpy as np
from torch import nn
os.umask(0o077);torch.set_num_threads(1)
def sha(f):return hashlib.sha256(P(f).read_bytes()).hexdigest()
def machine():
 torch.cuda.init()
 if torch.cuda.device_count()!=1:
  raise RuntimeError('Select a single training device')
 if not torch.version.hip:torch.use_deterministic_algorithms(True)
 return dict(torch=torch.__version__,numpy=np.__version__,hip=torch.version.hip,driver=sha(sys.argv[0]),common=sha(__file__))
cpu = P(sys.argv[0]).name == 'ktrain.py' and '--accelerator' not in sys.argv
device = 'cpu' if cpu else 'cuda'
env = dict(device=device, torch=torch.__version__, numpy=np.__version__) if cpu else machine()
print(env,flush=True)
def reset(seed):
 torch.manual_seed(seed);np.random.seed(seed);random.seed(seed)
 if not cpu:torch.cuda.reset_peak_memory_stats()
 return np.random.default_rng(seed)
def save(tag,meta,weights,**data):
 for a in data.values():
  if a.dtype.kind=='f':assert np.isfinite(a).all()
 np.savez(tag+'.npz',**data)
 torch.save(weights,tag+'.pt')
 result=dict(**meta,env=env,peak=0 if cpu else round(torch.cuda.max_memory_allocated()/2**20,1),weights=sha(tag+'.pt'),data=sha(tag+'.npz'))
 P(tag+'.json').write_text(json.dumps(result))
 print(tag,meta,flush=True)
def gpu(a):return torch.as_tensor(a,dtype=torch.float32,device=device)
