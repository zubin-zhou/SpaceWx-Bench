from common import *
import tempfile,zipfile,math,gc
base=P('weights')
model=base/'chronos2_public';wheel=next((base/'chronos_public').glob('chronos_forecasting*.whl'))
assert sha(wheel)=='0f0d9a1972f252d6cf584b9fa749bd1b389b3c1cf05a889c4130cb10652c2117'
assert sha(model/'config.json')=='ef1143bfdc9c0376d9a056eefca46cb4b1ec3d0ffacd541ff56feb40fb708031'
assert sha(model/'model.safetensors')=='ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42'
tmp=tempfile.TemporaryDirectory()
zipfile.ZipFile(wheel).extractall(tmp.name);sys.path.insert(0,tmp.name)
from chronos import Chronos2Pipeline
m=Chronos2Pipeline.from_pretrained(str(model.resolve()),dtype=torch.float32,local_files_only=True).model.eval().to('cuda')
m.requires_grad_(False)
class Update(nn.Module):
 def __init__(self,l):
  super().__init__();self.f=l
  self.left=nn.Parameter(torch.zeros(l.out_features,8,device='cuda'))
  self.right=nn.Parameter(torch.zeros(8,l.in_features,device='cuda'))
 def forward(self,x):
  return self.f(x)+2.*nn.functional.linear(nn.functional.linear(x,self.right),self.left)
keys=[n for n,x in m.named_modules() if n.endswith(('self_attention.q','self_attention.v')) and isinstance(x,nn.Linear)]
assert len(keys)==48
for key in keys:
 parent,sub=key.rsplit('.',1);setattr(m.get_submodule(parent),sub,Update(m.get_submodule(key)))
params={n:p for n,p in m.named_parameters() if p.requires_grad}
assert sum(p.numel() for p in params.values())==589824
def initial(seed):
 rng=reset(seed)
 with torch.no_grad():
  for name,p in params.items():
   if name.endswith('.left'):p.zero_()
   else:p.copy_(torch.randn_like(p)*.01)
 return rng
def ctx(task,fold):
 if task=='D6':
  d=dict(np.load('F'+fold+'.npz'));xs=[d[q] for q in 'avt'];ws=[np.full(len(x),1/len(x)) for x in xs[:2]]
  return xs,d['ya'],d['yv'],ws
 f=P('arrays')/task/fold
 parts=[dict(np.load(f/(part+'.npz'))) for part in ('train','val','test')]
 assert max(parts[0]['target'])<min(parts[1]['issue']) and max(parts[1]['target'])<min(parts[2]['issue'])
 xs=[a['x'].reshape(len(a['x']),24,-1)[:,:,0] for a in parts]
 return xs,parts[0]['y'],parts[1]['y'],[a['weight'] for a in parts[:2]]
def run(task,fold,seed):
 tag='T'+task+'_'+fold+'_'+str(seed);fn=tag+'.json'
 if P(fn).exists():return
 t=time.monotonic()
 rng=initial(seed)
 xs,y,Y,(w,W)=ctx(task,fold)
 h=74 if task=='D1' else ((int(fold)+3)//24 if task=='D6' else 26)
 steps=(h+15)//16
 ok=[np.isfinite(x[:,-1]) for x in xs]
 xt,yt=gpu(xs[0][ok[0]]),gpu(y[ok[0]])
 wgt=w[ok[0]].astype(float);wgt/=wgt.sum()
 assert len(xt)>0 and np.isfinite(wgt).all()
 @torch.no_grad()
 def infer(xx,batch=256):
  vals=[]
  for x in gpu(xx).split(batch):
   val=m(context=x,group_ids=torch.arange(len(x),device='cuda'),num_output_patches=steps).quantile_preds
   vals.append(val[:,10,h-1])
  return torch.cat(vals).cpu().numpy().astype(float)
 @torch.no_grad()
 def forecast(i):
  output=np.full(len(xs[i]),float(w@y),dtype=float);output[ok[i]]=infer(xs[i][ok[i]])
  assert np.isfinite(output).all()
  return output
 frozen=forecast(2)
 pick=np.flatnonzero(ok[2])[[0,-1]]
 np.testing.assert_allclose(infer(xs[2][pick],1),frozen[pick],rtol=0,atol=.01)
 opt=torch.optim.AdamW(list(params.values()),lr=1e-4,weight_decay=.01,foreach=True)
 b=8 if task=='D3' else 16;accum=1 if task=='D3' else 4
 group=torch.arange(b,device='cuda');xx=xt[:b].clone()
 target=torch.zeros(b,h,device='cuda');target[:,-1]=yt[:b];mask=torch.zeros_like(target);mask[:,-1]=1
 def back(xx,target,den):
  loss=m(context=xx,group_ids=group[:len(xx)],num_output_patches=steps,future_target=target,future_target_mask=mask[:len(xx)]).loss
  (loss*den).backward()
  return loss.detach()
 for par in params.values():par.grad=torch.zeros_like(par)
 graph=None
 if task=='D2' and not os.environ.get('NOGRAPH'):
  # Capture a single microbatch backward. Gradients accumulate in fixed buffers.
  stream=torch.cuda.Stream();stream.wait_stream(torch.cuda.current_stream())
  with torch.cuda.stream(stream):
   for _ in range(3):opt.zero_grad(set_to_none=False);ref=back(xx,target,1/accum)
   g0=torch.cat([p.grad.flatten() for p in params.values()]).clone()
  torch.cuda.current_stream().wait_stream(stream)
  opt.zero_grad(set_to_none=False);graph=torch.cuda.CUDAGraph()
  with torch.cuda.graph(graph,stream=stream):
   ll=back(xx,target,1/accum)
  opt.zero_grad(set_to_none=False);graph.replay();torch.testing.assert_close(ll,ref)
  torch.testing.assert_close(torch.cat([p.grad.flatten() for p in params.values()]),g0,atol=1.e-6,rtol=1.e-4)
  xx.copy_(xt[b:2*b]);target[:,-1]=yt[b:2*b];graph.replay()
  check=torch.cat([p.grad.flatten() for p in params.values()]).clone()
  opt.zero_grad(set_to_none=False);back(xx,target,1/accum)
  torch.testing.assert_close(check,g0+torch.cat([p.grad.flatten() for p in params.values()]),atol=1.e-6,rtol=1.e-4)
  print(tag,'graph checked',flush=True)
 grid=[1,2,4] if task in ['D2','D3'] else [2,4,8]
 best=np.inf;vals=[];times=[];iteration=0
 for ep in range(1,1+max(grid)):
  order=torch.as_tensor(rng.choice(len(xt),size=len(xt),replace=True,p=wgt),device='cuda')
  for chunk in order.split(b*accum):
   opt.zero_grad(set_to_none=False)
   for j in chunk.split(b):
    n=len(j);xx[:n].copy_(xt[j]);target[:n,-1].copy_(yt[j])
    if graph is not None and len(chunk)==b*accum:graph.replay()
    else:back(xx[:n],target[:n],n/len(chunk))
   norm=nn.utils.clip_grad_norm_(list(params.values()),1,foreach=True)
   opt.step();iteration+=1
   if iteration in [1,50,200] or iteration%1000==0:
    assert norm.isfinite().item()
    print(tag,iteration,round(time.monotonic()-t,2),float(norm),flush=True)
  if ep in grid:
   err=forecast(1)-Y;val=float(W@np.abs(err) if task=='D6' else np.sqrt(W@err**2))
   vals.append(val);assert np.isfinite(val)
   if val<best:
    state={k:v.detach().cpu().clone() for k,v in params.items()};best=val;choice=ep
  times.append(time.monotonic()-t);print(tag,ep,vals,times,flush=True)
 def restore():
  with torch.no_grad():
   for k,v in params.items():v.copy_(state[k])
 restore();pred=forecast(2);initial(seed);restore()
 np.testing.assert_allclose(pred,forecast(2),atol=1.e-5,rtol=0)
 assert any(a.abs().sum()>0 for k,a in state.items() if k.endswith('.left'))
 save(tag,dict(task=task,seed=seed,h=h,pick=choice,val=vals,seconds=time.monotonic()-t,graph=graph is not None,updates=iteration,direct=[int(u.sum()) for u in ok]),state,pred=pred,frozen=frozen)
for job in sys.argv[1:]:
 task,fold,seed=job.split(':');run(task,fold,int(seed));gc.collect();torch.cuda.empty_cache()
