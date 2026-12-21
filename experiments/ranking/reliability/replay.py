"""Reproduce the manuscript's retrospective reliability checks offline."""
from pathlib import Path
import argparse, csv, os, subprocess, sys, shutil, math
here=Path(__file__).resolve().parent
def run(src,*args):
 subprocess.run([sys.executable,'-B',str(src),*args],cwd=out,check=True)
def match(p):
 ref=here/'tables'/p.relative_to(out)
 if ref.read_bytes()==p.read_bytes():return
 def rows(f):
  with f.open(encoding='utf8',newline='') as stream:return list(csv.reader(stream))
 for a,b in zip(rows(ref),rows(p),strict=True):
  for x,y in zip(a,b,strict=True):
   if x!=y and not math.isclose(float(x),float(y),rel_tol=1e-10,abs_tol=1e-10):raise ValueError(p)
if __name__=='__main__':
 if not __debug__:raise RuntimeError('Run with assertions enabled')
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('destination',type=Path)
 ap.add_argument('--external',type=Path,help='Optional root of local NYISO and NHC source archives')
 args=ap.parse_args()
 out=args.destination.resolve()
 out.mkdir(parents=True)
 os.environ['OPENBLAS_NUM_THREADS']='1'
 run(here.parent/'certify/options/export.py','options')
 run(here/'transfer.py','audit1')
 run(here/'summarize.py','audit1')
 run(here/'evaluate.py','model1')
 run(here/'validate.py')
 run(here/'kp_stress.py','kp1')
 run(here/'check.py')
 run(here/'check_masks.py')
 if args.external:
  ext=here/'external'
  shutil.copytree(ext/'reference',out/'reference')
  raw=args.external.resolve()
  for folder in ['ny',*map(str,range(2016,2025))]:
   shutil.copytree(raw/folder,out/folder,ignore=shutil.ignore_patterns('*.hdr','*.json'))
  run(ext/'extract.py')
  run(ext/'prepare.py','NY','EP')
  run(ext/'cross.py','cross3')
  run(ext/'reverse.py')
 else:
  shutil.copytree(here/'tables/cross3',out/'cross3')
  print('External tasks: summarizing archived pair results. Supply --external to refit.')
 run(here/'summary.py','summary')
 for sub in ['audit1','model1','kp1','summary','cross3']:
  for f in (here/'tables'/sub).glob('*.csv'):match(out/sub/f.name)
 print('All reference tables agree.')
