import sys,hashlib,json,os,time,math,subprocess
from pathlib import Path
import numpy as np, torch
from torch import nn
import torch.nn.functional as F
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
meta=json.loads(Path('ingress/meta.json').read_text())
assert sha('ingress/rows.npz')==meta['sha']
raw=Path(os.environ['OMNI_DIR'])
def build():
 years=[]
 for yr in range(2022,2027):
  path=raw/f'omni2_{yr}.dat' if yr<2026 else raw/'omni2_2026_Jan-Sep.dat'
  assert sha(path)==meta['years'][str(yr)]
  dat=np.loadtxt(path,usecols=[0,1,2,40,24,23,16,8])
  n=(273 if yr==2026 else (366 if yr==2024 else 365))*24
  assert len(dat)==n and np.all(dat[:,0]==yr) and np.all(dat[:,1]==np.arange(n)//24+1) and np.all(dat[:,2]==np.arange(n)%24)
  years.append(dat[:,3:])
 d=np.vstack(years)
 d[d==[99999,9999,999.9,999.9,999.9]]=np.nan
 a=dict(np.load('ingress/rows.npz'))
 i=a['clock'][:,None]+np.arange(-73,-1)
 assert i.min()>=0 and i.max()<len(d)
 which=np.unique(i[a['group']==0]);mu=np.nanmean(d[which],0);sd=np.nanstd(d[which],0)
 assert np.all(sd>0)
 print('means',mu,'std',sd,'missing',np.isnan(d[np.unique(i)]).mean(0))
 z=np.clip((d-mu)/sd,-8,8)
 a['seq']=np.concatenate((np.nan_to_num(z),np.isnan(z)),1).astype('f')[i]
 x=a['x'];tr=a['group']==0;xm=np.average(x[tr],axis=0,weights=a['w'][tr]);xs=np.average((x[tr]-xm)**2,axis=0,weights=a['w'][tr])**.5
 a['x']=(x-xm)/xs
 assert np.isfinite(a['x']).all() and np.isfinite(a['seq']).all()
 np.savez('scale.npz',mu=mu,sd=sd,xm=xm,xs=xs)
 np.savez('train.npz',**a)
 Path('train.sha').write_text(sha('train.npz'))
class Net(nn.Module):
 def __init__(self,kind):
  super().__init__()
  self.patch=kind in ('patch','multi');self.inv=kind=='invert';self.words=kind in ('text','multi')
  self.tab=nn.Sequential(nn.Linear(4,32),nn.SiLU(),nn.Linear(32,32),nn.SiLU())
  width=32
  if self.patch or self.inv:
   self.project=nn.Linear(120 if self.patch else 144,32)
   self.pos=nn.Parameter(torch.randn(1,6 if self.patch else 5,32)*.05)
   self.attn=nn.TransformerEncoderLayer(32,4,64,.1,batch_first=True,activation='gelu')
   width+=32
  if self.words:
   self.emb=nn.Embedding(meta['vocab']+2,24,padding_idx=0)
   self.conv=nn.Conv1d(24,32,3,padding=1)
   width+=32
  self.pred=nn.Sequential(nn.Linear(width,32),nn.SiLU(),nn.Dropout(.1),nn.Linear(32,1))
 def forward(self,x,tok,seq):
  blocks=[self.tab(x)]
  if self.patch or self.inv:
   z=seq.reshape(-1,6,120) if self.patch else torch.cat([seq[:,:,:5],seq[:,:,5:]],1).transpose(1,2)
   blocks.append(self.attn(self.project(z)+self.pos).mean(1))
  if self.words:
   z=F.silu(self.conv(self.emb(tok).transpose(1,2)))
   blocks.append(z.masked_fill((tok==0)[:,None,:],-1e4).amax(2))
  return self.pred(torch.cat(blocks,1)).flatten()
def train(seed,card):
 assert sha('train.npz')==Path('train.sha').read_text()
 dev='cuda:0'
 assert torch.cuda.device_count()==1
 info=torch.cuda.get_device_properties(0)
 phys=subprocess.check_output(['nvidia-smi','-i',str(card),'--query-gpu=uuid,pci.bus_id,memory.free','--format=csv,noheader,nounits']).decode().strip()
 uuid,pci,free=phys.split(', ')
 assert uuid==os.environ['CUDA_VISIBLE_DEVICES'] and int(free)>4096 and str(info.uuid).lower()==uuid[4:].lower(),(info,phys,info.uuid)
 print(card,phys,info,torch.__version__,np.__version__,os.getpid(),flush=True)
 torch.cuda.set_per_process_memory_fraction(.16,0)
 torch.set_num_threads(1)
 torch.backends.cudnn.benchmark=False
 torch.backends.cudnn.deterministic=True
 torch.use_deterministic_algorithms(True)
 a=dict(np.load('train.npz'))
 assert np.all((a['tok']>0).any(1))
 x,tok,seq,w,y=[torch.as_tensor(a[k],device=dev,dtype=torch.long if k=='tok' else torch.float32) for k in ['x','tok','seq','w','y']]
 tr,va=[torch.as_tensor(np.flatnonzero(a['group']==g),device=dev) for g in (0,1)]
 assert len(tr)==7852 and len(va)==3489 and torch.all(y[tr]>=0) and torch.all(y[va]>=0)
 w=w/w[tr].mean()
 def infer(ix):
  net.eval()
  with torch.no_grad():
   return torch.cat([net(x[i],tok[i],seq[i]).sigmoid() for i in ix.split(512)])
 out=Path('fit'+str(seed));out.mkdir()
 metrics={}
 for kind in ['tab','patch','invert','text','multi']:
  torch.manual_seed(seed)
  net=Net(kind).to(dev)
  nn.init.constant_(net.pred[-1].bias,torch.logit((w[tr]*y[tr]).mean()).item())
  optim=torch.optim.AdamW(net.parameters(),lr=.002,weight_decay=.01)
  best=1e9;step=0;curve=[];ckpt=out/(kind+'.pt')
  rng=torch.Generator(device=dev).manual_seed(seed)
  for epoch in range(1,17):
   net.train(); losses=[]
   for i in tr[torch.randperm(len(tr),generator=rng,device=dev)].split(256):
    optim.zero_grad(set_to_none=True)
    loss=F.binary_cross_entropy_with_logits(net(x[i],tok[i],seq[i]),y[i],weight=w[i])
    loss.backward()
    grad=nn.utils.clip_grad_norm_(net.parameters(),1.,error_if_nonfinite=True)
    optim.step();step+=1;losses.append(loss.detach())
    if step==1:print(kind,'gate',loss.item(),grad.item(),flush=True)
   v=((infer(va)-y[va])**2).mean().item()
   trloss=torch.stack(losses).mean().item()
   assert math.isfinite(trloss) and math.isfinite(v)
   curve.append((epoch,step,trloss,v))
   if v<best:
    best=v;be=epoch;torch.save(net.state_dict(),ckpt)
   print(kind,*curve[-1],flush=True)
  assert step==496
  torch.save(net.state_dict(),out/(kind+'_final.pt'))
  net.load_state_dict(torch.load(ckpt,weights_only=True))
  pred=infer(torch.arange(len(tr),len(y),device=dev)).cpu().numpy()
  assert pred.shape==(29868,) and np.isfinite(pred).all() and abs(((pred[va.cpu().numpy()-len(tr)]-y[va].cpu().numpy())**2).mean()-best)<1e-6
  np.save(out/(kind+'.npy'),pred)
  metrics[kind]=dict(epoch=be,brier=best,curve=curve,params=sum(p.numel() for p in net.parameters()),best_sha=sha(ckpt),last_sha=sha(out/(kind+'_final.pt')),pred_sha=sha(out/(kind+'.npy')))
 (out/'completed.json').write_text(json.dumps(dict(seed=seed,card=card,phys=phys,peak=torch.cuda.max_memory_allocated(),models=metrics,code=sha(__file__),inputs=sha('train.npz')),indent=2))
if __name__=='__main__':
 if sys.argv[1]=='build':build()
 else:train(int(sys.argv[1]),int(sys.argv[2]))
