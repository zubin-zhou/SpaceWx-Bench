"""Cross-check predictions independent of the model code against the frozen C5 CSV evaluator."""
import argparse,csv,hashlib,importlib.util,json,math
from pathlib import Path
HERE=Path(__file__).resolve().parent

def main(c5,d,folder):
    mod=c5/'evaluate.py'
    spec=importlib.util.spec_from_file_location('scorer',mod)
    official=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(official)
    summary=json.loads((folder/'score.json').read_bytes())
    verification={}
    for model in ('small','bolt','chronos2'):
        with (folder/(model+'.csv')).open(encoding='utf8') as f: rows=list(csv.DictReader(f))
        cols=[k for k in rows[0] if k not in ('mission','issue','target')]
        if model=='small':
            for row in rows:
                if abs(float(row['gru'])-(float(row['gru0'])+float(row['gru1']))/2)>2e-9:raise ValueError('ensemble')
        for mission in ('psp','solo'):
            for col in cols:
                sub=[dict(mission=mission,issue=r['issue'],target=r['target'],prediction_kms=r[col]) for r in rows if r['mission']==mission]
                result=official.evaluate(d,mission,sub)
                matched=summary[mission]['all']
                scores=matched['methods'][col]
                errors=[result['orbit_weighted_rmse_kms']['submitted']-scores['rmse']]
                for s,b in [('source_ar','ar'),('persistence','last')]:
                    r=result['minus_'+s]
                    t=scores['vs_'+b]
                    errors.extend(x-y for x,y in zip([r['delta']]+r['ci95'],[t['delta']]+t['ci95']))
                if result['matched']!=matched['n'] or not all(math.isfinite(x) and abs(x)<1e-6 for x in errors):raise ValueError((col,mission,errors))
                verification[mission+'_'+col]={'submitted':len(sub),'scored':result['matched'],'max_abs_difference':max(map(abs,errors))}
    report={'official_evaluator_sha256':hashlib.sha256(mod.read_bytes()).hexdigest(),'all_verified':True,'rows':verification}
    (folder/'audit.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print('C5 v0.1 matched',len(verification),'checks')
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--c5',type=Path,required=True)
    a.add_argument('--panel',type=Path,required=True)
    a.add_argument('--folder',type=Path,default=HERE/'results')
    arg=a.parse_args()
    main(arg.c5,arg.panel,arg.folder)
