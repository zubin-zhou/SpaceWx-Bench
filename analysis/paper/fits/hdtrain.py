from common import *
import math
root=P('arrays/D2')
def load(yr):
 data=[];counts=None
 for part in ['train','val','test']:
  d=dict(np.load(root/yr/(part+'.npz')))
  assert d['columns'][-5]=='dst_nt_lag2' and d['columns'][-1]=='field_nt_lag2'
  x=d['x'].astype(float).reshape(-1,24,5);dst,s,n,bz,_=x.transpose(2,0,1)
  assert np.isfinite(dst[:,-1]).all()
  dr=s*np.maximum(0,-bz)*.001
  raw=np.dstack([x,dr,n*s**2])
  ok=(s[:,-1]>0)&(n[:,-1]>0)&np.isfinite(s[:,-1]+n[:,-1])
  press=7.26*np.sqrt(1.6726219e-6*n[:,-1]*s[:,-1]**2)-11
  def physics(active):
   good=ok&np.isfinite(dr[:,-1]) if active else ok
   z=dst[:,-1]-press
   for j in range(1,27):
    e=dr[:,-1]*np.exp(-j/6) if active else 0
    tau=2.4*np.exp(9.74/(4.69+e));dec=np.exp(-1/tau)
    z=z*dec-4.4*np.maximum(0,e-.49)*tau*(1-dec)
   return np.where(good,z+press,dst[:,-1]),~good
  q,m=physics(False);e,l=physics(True); table=np.c_[q,e]
  if part=='train':
   mu=raw.mean((0,1));sd=raw.std((0,1));a=table.mean(0);b=table.std(0)
   scale=d['y'].std();center=d['y'].mean()
  seq=gpu(np.dstack([np.nan_to_num((raw-mu)/sd),~np.isfinite(raw)]))
  tab=gpu(np.c_[(table-a)/b,m,l]);assert torch.isfinite(seq).all() and torch.isfinite(tab).all()
  data.append((seq,tab,np.c_[np.full_like(q,center),q,e],d.get('y'),d.get('weight')))
 return data,scale,[int(m.sum()),int(l.sum())]
class Net(nn.Module):
 def __init__(self):
  super().__init__();self.lstm=nn.LSTM(14,64,num_layers=2,bidirectional=True,batch_first=True)
  self.out=nn.Sequential(nn.Linear(132,64),nn.GELU(),nn.Dropout(.1),nn.Linear(64,1))
 def forward(self,x,z):
  _,(h,_)=self.lstm(x)
  return self.out(torch.cat([h[-2],h[-1],z],1)).flatten()
@torch.no_grad()
def predict(net,part,j,scale):
 net.eval();x,z,base,_,_=part
 return base[:,j]+torch.cat([net(u,v) for u,v in zip(x.split(512),z.split(512))]).cpu().numpy().astype(float)*scale
def run(yr,data,scale,count,seed,j):
 tag='HD'+yr+'_'+['direct','quiet','decay'][j]+'_'+str(seed)
 if P(tag+'.json').exists():return
 t=time.monotonic();rng=reset(seed)
 net=Net().cuda();opt=torch.optim.AdamW(net.parameters(),lr=.001,weight_decay=.01)
 x,z,base,y,w=data[0];v=data[1];Y,W=v[3:]
 yt=gpu((y-base[:,j])/scale);wt=gpu(w*len(y))
 track=[];best=np.inf;times=[]
 for ep in range(1,13):
  net.train()
  for k in torch.as_tensor(rng.permutation(len(y)),device='cuda').split(256):
   opt.zero_grad(set_to_none=True);loss=((net(x[k],z[k])-yt[k]).square()*wt[k]).mean();loss.backward()
   nn.utils.clip_grad_norm_(net.parameters(),1,error_if_nonfinite=True);opt.step()
  if ep%4==0:
   score=float(np.sqrt(W@(predict(net,v,j,scale)-Y)**2));track.append(score)
   if score<best:state=copy.deepcopy(net.state_dict());best=score;pick=ep
  times.append(round(time.monotonic()-t,2))
  if ep==1:print(tag,'epoch1',times[-1],flush=True)
 net.load_state_dict(state);pr=predict(net,data[2],j,scale);new=Net().cuda();new.load_state_dict(state)
 np.testing.assert_allclose(pr,predict(new,data[2],j,scale),atol=1e-5)
 save(tag,dict(seed=seed,fold=yr,arm=j,params=sum(p.numel() for p in net.parameters()),fallback=count,val=track,pick=pick,seconds=time.monotonic()-t,times=times),{k:v.cpu() for k,v in state.items()},pred=pr,phys=data[2][2][:,1:])
print('starting HIP full fold',flush=True)
for arg in sys.argv[1:]:
 yr,se,sel=arg.split('-');data,scale,count=load(yr)
 for seed in se:
  for j in sel:run(yr,data,scale,count,[17,43,101][int(seed)],int(j))
