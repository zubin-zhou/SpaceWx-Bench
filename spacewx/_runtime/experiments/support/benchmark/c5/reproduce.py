"""C5 v0.2. Rebuild the C5 archive from public responses and compare the frozen model outputs.
--refit repeats the source-only fits and both frozen-weight zero-shot inferences.
"""
from pathlib import Path
import os,sys,subprocess,hashlib,urllib.request,urllib.parse,json,tempfile,argparse
HERE=Path(__file__).resolve().parent

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(2**20),b''):h.update(b)
    return h.hexdigest()

def assets(cache,online):
    from models import REV,LOCK
    for rel,expected in LOCK.items():
        f=cache/rel
        if f.exists():
            if sha(f)!=expected:raise ValueError('Wrong local asset '+rel)
            continue
        if not online:raise FileNotFoundError('Asset missing. Use --fetch-models to download official assets: '+rel)
        if f.name.endswith('.whl'):
            package,version=f.name.split('-')[:2]
            with urllib.request.urlopen(f'https://pypi.org/pypi/{package}/{version}/json',timeout=45) as conn:
                items=json.load(conn)['urls']
            url,=[z['url'] for z in items if z['filename']==f.name and z['digests']['sha256']==expected]
            if urllib.parse.urlparse(url).hostname!='files.pythonhosted.org': raise ValueError('Unexpected provider')
        else:
            model,version=REV[f.parent.name]
            url=f'https://huggingface.co/{model}/resolve/{version}/{f.name}'
        f.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=f.parent) as tmp:
            dest=Path(tmp)/f.name
            with urllib.request.urlopen(url,timeout=120) as reader,dest.open('wb') as writer:
                for part in iter(lambda:reader.read(2**20),b''):writer.write(part)
            if sha(dest)!=expected:raise ValueError('Official asset mismatch '+rel)
            dest.replace(f)

def run(core,cache,out,refit,weights,online):
    if out.exists() and any(out.iterdir()):raise ValueError('Choose a fresh output directory')
    out.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,CUDA_VISIBLE_DEVICES='',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',
             HF_HUB_DISABLE_PROGRESS_BARS='1')
    def launch(script,*args):
        subprocess.run([sys.executable,'-B',str(script),*map(str,args)],check=True,env=env)
    panel=out/'base'
    launch(core/'replay.py','--data',cache,'--out',panel)
    import shutil
    for method in ['small','bolt','chronos2']:
        for suffix in ['.csv','.json']:
            f=HERE/'results'/(method+suffix)
            (out/'frozen').mkdir(exist_ok=True)
            shutil.copyfile(f,out/'frozen'/f.name)
    def score(path):
        launch(HERE/'score.py','--panel',panel,'--folder',path)
        launch(HERE/'audit.py','--panel',panel,'--folder',path,'--c5',core)
    score(out/'frozen')
    comparisons={}
    if refit:
        assets(weights,online)
        for tag in ['small','bolt','chronos2']:
            launch(HERE/'models.py',tag,'--c5',core,'--data',cache,'--panel',panel,'--weights',weights,'--out',out/'fresh')
            comparisons[tag]=sha(out/'fresh'/(tag+'.csv'))==sha(out/'frozen'/(tag+'.csv'))
        score(out/'fresh')
    details={'refit':refit,'forecast_bytes_identical':comparisons,'scores':{n:sha(out/n/'score.json') for n in (['frozen','fresh'] if refit else ['frozen'])}}
    (out/'verification.json').write_text(json.dumps(details,indent=2)+'\n',encoding='utf8')
    print(details)
    if not all(comparisons.values()):raise ValueError('Check numeric differences against this platform before claiming exact replay')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--data',type=Path,default=HERE/'public_input')
    p.add_argument('--out',type=Path,default=HERE/'rebuild')
    p.add_argument('--weights',type=Path,default=HERE/'weights')
    p.add_argument('--refit',action='store_true')
    p.add_argument('--fetch-models',action='store_true')
    a=p.parse_args()
    run(HERE/'core',a.data.resolve(),a.out.resolve(),a.refit,a.weights.resolve(),a.fetch_models)
