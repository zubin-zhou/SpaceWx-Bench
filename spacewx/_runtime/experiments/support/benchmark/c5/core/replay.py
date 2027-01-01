"""Run a self-contained historical replay. No need for the parent AlphaSolar project."""
import argparse, pathlib, sys, subprocess, shutil, os, hashlib, json, csv
HERE=pathlib.Path(__file__).resolve().parent
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--data',type=pathlib.Path,default=HERE/'public_input')
    p.add_argument('--out',type=pathlib.Path,default=HERE/'rebuild')
    args=p.parse_args()
    data,out=args.data.resolve(),args.out.resolve()
    if out.exists() and any(out.iterdir()):raise SystemExit('Select a new output folder.')
    env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    def run(script,*params):
        subprocess.run([sys.executable,'-B',str(HERE/script),*map(str,params)],check=True,env=env)
    run('retrieve.py','--data',data)
    run('build.py','--data',data,'--out',out)
    shutil.copyfile(out/'receipts.json',out/'public_receipts.json')
    run('score.py','--out',out)
    run('verify.py','--out',out)
    run('forecast.py','--data',data,'--out',out)
    run('independent_daily.py','--data',data,'--out',out)
    run('evaluate.py','--out',out,'--selftest')
    for m in ['psp','solo']:
        with (out/'daily_pairs.csv').open(encoding='utf-8') as f, (out/(m+'_example.csv')).open('w',encoding='utf-8',newline='') as g:
            writer=csv.writer(g,lineterminator='\n')
            writer.writerow(['mission','issue','target','prediction_kms'])
            for row in csv.DictReader(f):
                if row['mission']==m:writer.writerow([m,row['issue'],row['target'],row['last']])
    result={'status':'passed','checksums':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(out.iterdir()) if f.is_file()}}
    (out/'acceptance.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
