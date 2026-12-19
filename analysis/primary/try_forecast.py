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
    args.add_argument('--replay',action='store_true',help='Apply the same D7 predictor to every candidate bulletin and certify the hit gap versus Fusion.')
    group=args.add_mutually_exclusive_group()
    group.add_argument('--templates',action='store_true',help='Write all three input templates, without scoring. Requires --replay.')
    group.add_argument('--model',type=Path,help="Trusted local Python file defining candidates('D7'). Requires --replay.")
    group.add_argument('--from-csv',type=Path,help='Folder with calls.csv, valid.csv and options.csv. Requires --replay.')
    a=args.parse_args()
    if a.replay:
        from bridge import bridge
        try:
            bridge(a.out,a.model,a.from_csv,a.templates)
        except (OSError,ValueError,KeyError,ImportError,AttributeError,csv.Error,subprocess.CalledProcessError) as e:
            args.error(str(e))
    elif a.model or a.from_csv or a.templates:
        args.error('Use --replay with --model, --templates or --from-csv.')
    else:
        example(a.out)
