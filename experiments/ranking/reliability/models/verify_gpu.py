from train import *
torch.set_num_threads(1)
torch.use_deterministic_algorithms(True)
torch.backends.cudnn.deterministic=True
assert torch.cuda.device_count()==1 and str(torch.cuda.get_device_properties(0).uuid)==os.environ['CUDA_VISIBLE_DEVICES'][4:]
torch.cuda.set_per_process_memory_fraction(.16,0)
a=dict(np.load('train.npz'))
ii=np.where(a['group']!=0)[0]
v=a['group'][ii]==1
x,tok,seq=[torch.as_tensor(a[k][ii],dtype=torch.long if k=='tok' else torch.float32) for k in ['x','tok','seq']]
for seed in (17,43,101):
 out=Path('fit'+str(seed));m=json.loads((out/'completed.json').read_text())
 assert m['code']==sha(Path(__file__).with_name('train.py')) and m['inputs']==sha('train.npz') and len(m['models'])==5
 for kind,r in m['models'].items():
  model=Net(kind).eval()
  for suffix,key in [('_final.pt','last_sha'),('.pt','best_sha')]:
   f=out/(kind+suffix)
   assert sha(f)==r[key]
   model.load_state_dict(torch.load(f,map_location='cpu',weights_only=True))
   assert all(torch.isfinite(p).all() for p in model.parameters())
  assert r['curve'][-1][:2]==[16,496] and min(row[-1] for row in r['curve'])==r['brier']
  file=out/(kind+'.npy')
  assert sha(file)==r['pred_sha']
  p=np.load(file)
  with torch.no_grad():
   pred=torch.cat([model(h,t,s).sigmoid() for h,t,s in zip(x.split(384),tok.split(384),seq.split(384))]).numpy()
  err=np.abs(pred-p).max()
  print('cpu delta',seed,kind,err,flush=True)
  model.cuda()
  with torch.no_grad():
   gpu=torch.cat([model(h.cuda(),t.cuda(),s.cuda()).sigmoid() for h,t,s in zip(x.split(512),tok.split(512),seq.split(512))]).cpu().numpy()
  assert np.array_equal(gpu,p),np.abs(gpu-p).max()
  np.save(out/(kind+'_cpu.npy'),pred)
  assert abs(np.mean((p[v]-a['y'][ii][v])**2)-r['brier'])<1e-6
  print(seed,kind,r['epoch'],r['params'],err,flush=True)
print('VERIFIED')

np.savez_compressed('refit.npz', **{str(seed)+'_'+f.stem:np.load(f,allow_pickle=False)
    for seed in (17,43,101) for f in Path('fit'+str(seed)).glob('*.npy')})
