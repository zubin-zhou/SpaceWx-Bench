"""Fit a bulletin-only D7 forecast. Export validation and test CSV files, then score both."""
import argparse, csv, os, subprocess, sys
from pathlib import Path
from types import SimpleNamespace
for key in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):
    os.environ[key]='1'
here=Path(__file__).resolve().parent
root=here.parents[1]
sys.path[:0]=[str(root),str(root/'experiments/controls')]
import numpy as np
from spacewx.selection import ridge
from controlled import Controlled
from spacewx import core
import bench

def example(out):
    out=out.resolve()
    if out.exists():
        raise SystemExit(f'{out} already exists. Choose a fresh directory with --out.')
    out.mkdir(parents=True)
    s=Controlled('KP').split
    def features(d):
        # The first column (the native probability) is deliberately omitted.
        x=d.x[:,[1,2]]
        return SimpleNamespace(x=x,y=d.y,mask=np.isfinite(x),weight=d.weight)
    def choice(alpha):
        fit=ridge(features(s.train),alpha,True)
        val=fit(features(s.val))
        return np.mean((val-s.val.y)**2),alpha,val,fit
    loss,alpha,pred,fn=min(choice(a) for a in [.001,.1,1.])
    print("Training choice",alpha,"validation Brier",loss)
    with (out/'valid.csv').open('x',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow(['group','issue_utc','target_utc','prediction'])
        w.writerows(zip(s.val.group,s.val.issue,s.val.target,pred,strict=True))
    with (out/'calls.csv').open('x',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow(bench.FIELDS)
        for (panel,k),p in zip(bench.schedule(core.load_dataset('KP'),core),fn(features(s.test)),strict=True):
            w.writerow(bench.row(panel,k)+[p])
    subprocess.run([sys.executable,'-B',here/'bench.py','score','D7','--csv',out/'calls.csv',
                    '--validation',out/'valid.csv','--out',out/'report','--note','Bulletin and lead only. Missing fields use training imputation.'],check=True)

if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('--out',type=Path,required=True)
    example(args.parse_args().out)
