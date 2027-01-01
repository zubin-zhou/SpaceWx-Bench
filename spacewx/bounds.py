"""Check storm warning savings using the no-Dst proxy fitted in the frozen study."""
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from .physical import sha, write
from .reproduction import ROOT, KITS


def bounds(out):
    stem,digest,_=KITS['frozen']
    archive=ROOT/'kits'/(stem+'.zip')
    if sha(archive)!=digest:
        raise ValueError('Frozen checksum mismatch')
    with TemporaryDirectory() as folder:
        with zipfile.ZipFile(archive) as z:
            z.extractall(folder)
        base=Path(folder)/stem
        shutil.copyfile(base/'r1_no_dst/fit.npz',base/'proxy.npz')
        result=subprocess.check_output([sys.executable,str(ROOT/'paper/table8a/verify.py'),
                                        '--worker',folder],cwd=ROOT)
        rows=json.loads(result)
        limits=[sum(r['saved_hours'] for r in rows if r['endpoint']==side) for side in ('min','max')]
        if limits!=[186,378]:
            raise ValueError(f'D7-R endpoints changed: {limits}')
        write(out,dict(task='D7-R',hours=limits,annual=rows))

def rankings(out):
    from .physical import convert
    stem='SpaceWx-Bench-Physics'
    archive=ROOT/'kits'/(stem+'.zip')
    if sha(archive)!='d49d04ce4cd9005673d6024a1622ad91d7c2aeff1abed1b1624e414ff3f263f0':
        raise ValueError('Physics checksum mismatch')
    with TemporaryDirectory() as folder:
        with zipfile.ZipFile(archive) as z:
            z.extractall(folder)
        base=Path(folder)/stem
        for part in ('selection','verify_sets'):
            subprocess.run([sys.executable,'-B',str(base/'src'/(part+'.py')),str(base),str(base/'roster')],
                           check=True,stdout=subprocess.DEVNULL,env=dict(os.environ,OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",OMP_NUM_THREADS="1"))
        for f in (base/'roster').glob('*.csv'):
            convert(f,out/f.name)


def audit_pairs(out):
    from .physical import convert
    stem,digest,_=KITS['audit']
    archive=ROOT/'kits'/(stem+'.zip')
    if sha(archive)!=digest:
        raise ValueError('Audit checksum mismatch')
    with TemporaryDirectory() as folder, zipfile.ZipFile(archive) as z:
        convert(Path(z.extract(stem+'/pairs.csv',folder)),out/'pairs.csv')
