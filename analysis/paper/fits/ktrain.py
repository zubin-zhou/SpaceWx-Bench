from common import *
assert P('kin.npz').is_file(), 'Prepare the proxy study with kprep.py first'
f=dict(np.load('kin.npz')); x=gpu(f['x']);opt=gpu(f['opt']);y=gpu(f['y']);idx=torch.as_tensor(f['index'],device=device,dtype=torch.long)
class Net(nn.Module):
 def __init__(self):
  super().__init__()
  self.r=nn.LSTM(16,64,2,dropout=.1,batch_first=True)
  self.a=nn.Sequential(nn.Linear(64,32),nn.Tanh(),nn.Linear(32,1,bias=False))
  self.o=nn.Sequential(nn.Linear(68,32),nn.GELU(),nn.Linear(32,1))
 def forward(self,u,z):
  h=self.r(z)[0]
  return self.o(torch.cat([(self.a(h).softmax(1)*h).sum(1),u],1)).flatten()
@torch.no_grad()
def predict(net,a,z):
 net.eval(); n=len(a);k=(-n)%512
 if k:a,z=torch.cat([a,a[:k]]),torch.cat([z,z[:k]])
 return torch.cat([net(u,w).sigmoid() for u,w in zip(a.split(512),z.split(512))])[:n].cpu().numpy().astype(float)
def run(src,seed):
 tag='K'+src+str(seed)
 if P(tag+'.json').exists():return
 rng=reset(seed);t=time.monotonic();net=Net().to(device);z=gpu(f['Q' if src=='B' else src])
 if src=='B':z=torch.zeros_like(z)
 optimizer=torch.optim.AdamW(net.parameters(),lr=.002,weight_decay=.01)
 states={};vals=[];preds=[];options=[]
 for ep in range(1,17):
  net.train()
  for j in torch.as_tensor(rng.permutation(len(y)),device=device).split(256):
   optimizer.zero_grad(set_to_none=True);loss=nn.functional.binary_cross_entropy_with_logits(net(x[j],z[j]),y[j]);loss.backward()
   nn.utils.clip_grad_norm_(net.parameters(),1,error_if_nonfinite=True);optimizer.step()
  if ep in (4,8,16):
   states[ep]={k:v.detach().cpu().clone() for k,v in net.state_dict().items()}
   pp=predict(net,x,z);oo=predict(net,opt,z[idx]);same=np.all(f['x'][f['index']]==f['opt'],1)
   np.testing.assert_allclose(pp[f['index'][same]],oo[same],atol=1e-6,rtol=0)
   oo[same]=pp[f['index'][same]]
   if src=='B':
    for arr,pr in [(f['opt'],oo),(f['x'],pp)]:
     _,i,inv=np.unique(arr,axis=0,return_index=True,return_inverse=True)
     np.testing.assert_allclose(pr,pr[i][inv.ravel()],atol=1e-6);pr[:]=pr[i][inv.ravel()]
   vals.append(float(np.mean((pp[f['code']==1]-f['v'])**2)))
   preds.append(pp);options.append(oo)
 check=Net().to(device)
 for ii,(ep,state) in enumerate(states.items()):
  check.load_state_dict(state);np.testing.assert_allclose(predict(check,x,z),preds[ii],atol=1e-6)
 save(tag,dict(val=vals,seconds=time.monotonic()-t,seed=seed,params=sum(p.numel() for p in net.parameters())),states,pred=np.stack(preds),options=np.stack(options),ids=f['ids'])
for k in [arg for arg in sys.argv[1:] if arg!="--accelerator"]:run(k[0],int(k[1:]))
