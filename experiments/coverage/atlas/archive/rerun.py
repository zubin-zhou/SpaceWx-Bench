"""Windows x64 Developer PowerShell with cl. Usage: python rerun.py REPOSITORY EMPTY_NEW_PATH"""
import sys,os,shutil,subprocess as sp,hashlib,time,json
from pathlib import Path
pin='4b9856e0a91f6d23711921f4787c62bc46aa8aa7'
src=Path(__file__).resolve().parent
def sha(f):return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def main(repo,out):
 assert sys.version_info[:2]==(3,11) and __debug__
 root=repo.resolve();ex=root/'experiments'
 assert sp.check_output(['git','-C',root,'rev-parse','HEAD'],text=True).strip()==pin
 assert not sp.check_output(['git','-C',root,'status','--porcelain']).strip()
 env=dict(os.environ,OPENBLAS_NUM_THREADS='1',PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',REP=str(root),EXPERIMENTS=str(ex))
 out.mkdir()
 for name in ['PLAN.md','engine.cpp']:
  f=ex/'unified/matrix'/name;assert sha(f)==sha(src/name)
  shutil.copyfile(f,out/name)
 for f in ['core','outage','control','history','windows','cross','reverse_history','audit','witness']:
  shutil.copyfile(src/(f+'.py'),out/(f+'.py'))
 def run(*cmd):
  print('running',cmd[-1],flush=True)
  sp.run(cmd,cwd=out,env=env,check=True)
 py=[sys.executable,'-B','-u']
 run('cl','/O2','/EHsc','/LD','/nologo','engine.cpp')
 run(*py,ex/'certify/options/export.py','options')
 run(*py,ex/'certify/options/fit_csv.py','options','preds')
 for name in ['outage','control','windows','audit','cross','witness','reverse_history']:
  run(*py,name+'.py')
 results={f.name:sha(f) for f in out.glob('*.csv')}
 assert results and results=={f.name:sha(f) for f in src.glob('*.csv')}
 (out/'reproduction.json').write_text(json.dumps(dict(source=pin,tables=results),indent=2))
 print('verified',len(results))
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
