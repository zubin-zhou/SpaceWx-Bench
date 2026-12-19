"""Diagnostics for the official primary calendar. No optional numerical libraries."""
import sys,os,json,csv,hashlib,io
from pathlib import Path
from wx_metrics import *
from spacewx.selection import ridge
from spacewx.core import load_dataset,read,sha
from controlled import Controlled

HERE=Path(__file__).resolve().parent
PROB=('D4','D5','D7')
NAMES={'D1':'Wind field','D2':'Dst','D3':'Solar wind transfer','D4':'Kp outlook',
       'D5':'X1+ days','D6':'F10.7','D7':'Joint Kp'}

def folds(t,ds):
    return list((Controlled(ds.task) if t in PROB else ds).splits())

def validate_keys(t,part,using=None,output=None):
    fields=['group','issue_utc','target_utc','prediction']
    keys=[(g,i,u) for g,i,u in zip(part.group,part.issue,part.target)]
    require(len(set(keys))==len(keys),'Duplicate validation keys')
    if output is not None:
        output.parent.mkdir(parents=True,exist_ok=True)
        with output.open('x',encoding='utf8',newline='') as f:
            w=csv.writer(f);w.writerow(fields);w.writerows([*k,''] for k in keys)
        print(len(keys),'validation rows in',output)
        return
    payload=using.read_bytes()
    r=csv.reader(io.StringIO(payload.decode('utf-8-sig')),strict=True)
    require(next(r,None)==fields,'Use the validation-template command')
    d={};valid=set(keys)
    for row in r:
        key=tuple(row[:-1])
        require(len(row)==4 and key in valid and key not in d,'Bad or duplicate validation keys')
        p=float(row[-1])
        require(0<=p<=1 and np.isfinite(p),'Invalid validation probability')
        d[key]=p
    require(len(d)==len(keys),'Incomplete validation predictions')
    return np.array([d[k] for k in keys]),hashlib.sha256(payload).hexdigest()

def reference(t,parts):
    import json
    alphas=json.loads((HERE/'ridge_alpha.json').read_text())
    valid=[];test=[]
    for s in parts:
        require(max(s.train.target)<min(s.val.issue) and max(s.val.target)<min(s.test.issue),'Split order')
        fn=ridge(s.train,alphas[s.task+'_'+s.fold],t in PROB)
        for a,q in [(s.val,valid),(s.test,test)]:
            p=fn(a)
            q.append(np.maximum(p,0) if t=='D6' else p)
    return np.concatenate(test),np.concatenate(valid)

def panels(t,ds,parts):
    k=ds.task
    if t in ('D1','D2','D3'):
        ledger=ds.calendar/{'D1':'input-grid/d1/ledger.csv','D2':'dst-grid/inputs/grid.csv',
                            'D3':'input-grid/d3/ledger.csv'}[t]
        truth={(r.get('mission',''),r['issue_utc'],r['target_utc']):r['truth_kms' if t=='D3' else 'truth_nt'] for r in read_csv(ledger)}
        i=0
        for s in parts:
            mission=s.fold.split('-')[2] if t=='D3' else ''
            for a,b,g in zip(s.test.issue,s.test.target,s.test.group):
                yield i,s.fold,b,g,truth[mission,a,b]
                i+=1
    else:
        rows=read(k,'test')
        tb={r['target_utc']:r for r in read(k,'verify')}
        for i,r in enumerate(rows):
            if t in ('D4','D5') and (r['clock'],r['cycle'])!=('header','2'):continue
            if t=='D7' and r['lead']!='24':continue
            u=r['target_utc']
            panel=r['lead_h'] if t=='D6' else (r['issue_utc'][:4] if t=='D7' else r['period'])
            yield i,panel,u,None,tb[u][{'D4':'gfz','D5':'edited','D6':'flux','D7':'gfz'}[t]]

def paired(t,ii,y,date,g,panel,pr,base):
    loss=np.abs(np.stack([base[ii],pr[ii]],axis=1)-y[:,None])
    if t!='D6':loss=loss**2
    rows=[]
    for span in ([0] if t=='D3' else [28,14,56]):
        rng=np.random.default_rng(20261219+int(t[-1])*100+span)
        if t=='D3':
            both=[block_scores(date[panel==k],loss[panel==k],0,rng,orbits=g[panel==k]) for k in np.unique(panel)]
            n=sum(x[0] for x in both);b=np.mean([np.sqrt(x[1]) for x in both],axis=0)
        else:
            n,b=block_scores(date,loss,span,rng)
            if t in ('D1','D2'):b=np.sqrt(b)
        diff=b[:,0]-b[:,1]
        if np.abs(diff).max()<1e-12:diff[:]=0
        rows.append(dict(task=t,days=span,clusters=n,verified=len(y),ridge=float(b[0,0]),entry=float(b[0,1]),
                         **gain_interval(diff[0],diff[1:],True)))
    return rows

def dst(ds,date,y,pred):
    hourly=read_csv(ds.calendar/'dst-grid/inputs/hourly.csv')
    days=np.array([r['target_utc'][:13] for r in hourly],'datetime64[h]')
    z=np.array([float(r['truth_nt']) for r in hourly])
    d=date.astype('U13').astype('datetime64[h]')
    require(np.all(np.diff(days).astype(int)==1) and np.array_equal(z[(d-days[0]).astype(int)],y),'Dst grid')
    ids=np.flatnonzero(z<=-50);groups=np.split(ids,np.flatnonzero(np.diff(ids)>24)+1)
    rows=[]
    for name,x in pred.items():
        for band in ['storm','strong']:
            mask=np.zeros(len(d),bool)
            values=[];timing=[];possible=0
            for u in groups:
                if band=='strong' and z[u].min()>-100:continue
                possible+=1
                v=(d>=days[u[0]])&(d<=days[u[-1]])
                if not v.any():continue
                mask|=v
                a=x[v];b=y[v]
                values.append([np.sqrt(((a-b)**2).mean()),abs(a.min()-b.min()),a.min()-b.min()])
                if len(a)>1 and (a==a.min()).sum()==(b==b.min()).sum()==1:
                    timing.append(abs(a.argmin()-b.argmin())*3)
            rm,ma,bias=map(float,np.mean(values,axis=0))
            rows.append(dict(model=name,band=band,total_events=possible,events=len(values),rows=int(mask.sum()),
                pooled_rmse=float(np.sqrt(np.mean((x[mask]-y[mask])**2))),event_rmse=rm,min_mae=ma,min_bias=bias,
                unique_min_events=len(timing),timing_mae_h=float(np.mean(timing)) if timing else None))
    return rows

def storm_alerts(split,p,valid,cuts_given,folder):
    s=split.test
    tt,ix,z=join_leads(s.issue,s.target,s.x[:,2],p)
    spec=HERE/'kp_reference.csv'
    rows=read_csv(spec)
    require([r['target'] for r in rows]==list(tt),'R1 target mismatch')
    if valid is not None:
        v=split.val
        _,vi,score=join_leads(v.issue,v.target,v.x[:,2],valid)
        require(np.array_equal(v.y[vi[0]],v.y[vi[1]]),'Lead mismatch')
        q,meta=cuts(v.y[vi[0]],score)
        mode='own validation, joint 5% negative cap'
    else:
        mode='user-specified fixed cutoffs' if cuts_given is not None else 'transferred Fusion cutoffs, no validation cap claimed'
        q=np.array(cuts_given if cuts_given is not None else [0.07448249508331978,0.06846186445346425])
        require(np.all((q>=0)&(q<=1)),'Invalid cutoffs')
        meta=dict(q24=float(q[0]),q48=float(q[1]))
    truth={r['target_utc']:int(r['gfz']) for r in read('KP','verify')}
    y=np.array([truth[u] for u in tt])
    alerts={'entry':z>q[:,None]}
    for name in ['Native','Bulletin','Combined']:
        alerts[name]=(np.array([int(r[name]) for r in rows])&np.array([[1],[2]]))>0
    summary=[];events=[];annual=[]
    for quiet in [3,24]:
        for first in [False,True]:
            parts=[]
            for yr in ['2025','2026']:
                ix=tt.astype('U4')==yr
                boot=day_boot(tt[ix],seed=20261219+int(yr))
                spans={k:detect(tt[ix],y[ix],v[:,ix],quiet,first) for k,v in alerts.items()}
                if quiet==3 and not first:
                    for key,label in [('entry','Entry'),('Native','Measurements'),('Bulletin','Bulletin'),('Combined','Fusion'),(None,'Silence')]:
                        hits=int(spans[key].hit.sum()) if key else 0
                        false=int(spans[key].false.sum()) if key else 0
                        annual.append(dict(year=yr,service=label,events=len(spans['entry'].onset),
                                           hits=hits,false_hours=false,u48=48*hits-false))
                for j in spans['entry'].onset:
                    events.append(dict(year=yr,quiet_h=quiet,match='onset' if first else 'any',onset=tt[ix][j],**{k:int(b.hours[j]) for k,b in spans.items()}))
                parts.append((spans,boot))
            for k in ['Bulletin','Native','Combined']:
                diffs=[change(a[k],a['entry']) for a,_ in parts]
                samples=sum(uncertainty(a[k],a['entry'],f) for a,f in parts)
                summary.append(dict(reference=k,quiet_h=quiet,match='onset' if first else 'any',
                                    **{s:sum(x[s] for x in diffs) for s in diffs[0]},**limits(samples)))
    save(folder/'warnings.csv',summary);save(folder/'events.csv',events)
    save(folder/'annual.csv',annual)
    return dict(annual=annual,mode=mode,paired_targets=len(tt),excluded_calls=len(p)-2*len(tt),**meta,changes=summary[:3])

def flare(split,p,b,valid,bval,folder):
    # This is a D5 diagnostic, not an option-by-option R2 replay.
    test=read('D5','test')
    keys={(r['target_utc'],r['cycle']):i for i,r in enumerate(test) if r['clock']=='header'}
    truth={r['target_utc']:int(r['edited']) for r in read('D5','verify') if r['edited']}
    dates=sorted(truth);ix=np.array([[keys[u,str(j)] for u in dates] for j in range(3)])
    y=np.array([truth[t] for t in dates])
    v=split.val
    q={(u,g):i for i,(u,g) in enumerate(zip(v.target,v.group))}
    vi=np.array([[q[t,'header/'+str(j)] for t in sorted(set(v.target))] for j in range(3)])
    base,meta=cuts(v.y[vi[0]],bval[vi])
    threshold=base if valid is None else cuts(v.y[vi[0]],valid[vi])[0]
    flags={name:(values[ix]>cut[:,None]).any(0) for name,values,cut in [('entry',p,threshold),('ridge',b,base)]}
    a=flags['entry'];r=flags['ridge']
    save(folder/'flare_days.csv',[dict(target=u,positive=int(y[i]),entry=int(a[i]),ridge=int(r[i])) for i,u in enumerate(dates)])
    return dict(mode='transferred ridge validation cutoffs' if valid is None else 'own validation, joint 5% negative cap',
                entry_cutoffs=threshold.tolist(),ridge_cutoffs=base.tolist(),verified_days=len(y),positive_days=int(y.sum()),
                hits=int(y[a].sum()),extra=int(y[a&~r].sum()),lost=int(y[~a&r].sum()),
                false_days=int((a&(y==0)).sum()),ridge_false_days=int((r&(y==0)).sum()))

def perform(t,ds,folder,order,values,validation=None,thresholds=None):
    sp=folds(t,ds)
    baseline,bval=reference(t,sp)
    require(len(order)==len(baseline) and np.isfinite(values).all(),'Submission order')
    # Align each prediction to the feature split before accessing the verifying label.
    expected=[(u,v) for part in sp for u,v in zip(part.test.issue,part.test.target)]
    require(expected==[(k.get('issue_utc',k.get('decision_utc')),k['target_utc']) for _,k in order],
            'The submission order differs from the evaluation split')
    valid=identity=None
    if validation is not None:
        valid,identity=validation
    parts=list(panels(t,ds,sp))
    ok=[r for r in parts if r[-1]!='']
    ii,panel,date,g,y=map(np.asarray,zip(*ok));y=y.astype(float)
    tests=paired(t,ii,y,date,g,panel,values,baseline)
    main,=[r for r in read_csv(folder/'primary.csv') if r['task']==t]
    require(abs(float(main['score'])-tests[0]['entry'])<1e-8 and abs(float(main['score'])+float(main['ridge_minus_entry'])-tests[0]['ridge'])<1e-8,'Primary check failed')
    save(folder/'paired.csv',tests)
    data=dict(task=t,scheduled=len(order),primary=len(parts),verified=len(ii),distinct_targets=len(set(date)) if t!='D3' else len(set(zip(panel,date))),
              paired=tests[0],validation_sha256=identity,engine_sha256=sha(Path(__file__)),metrics_sha256=sha(HERE/'wx_metrics.py'))
    pk={'entry':values[ii],'ridge':baseline[ii]}
    if t in PROB:
        rate=float(sp[0].train.y@sp[0].train.weight)
        coef=json.loads((HERE/'bulletin.json').read_bytes())[t]
        require(abs(coef['training_rate']-rate)<1e-10,'Training frequency mismatch')
        x=sp[0].test.x[ii,1 if t=='D7' else 2]
        logit=coef['intercept']+coef['coef']*(x-coef['mean'])/coef['sd']
        single=np.where(np.isfinite(x),1/(1+np.exp(-logit)),rate)
        require(abs(((single-y)**2).mean()-coef['check_brier'])<1e-10,'Single-bulletin score mismatch')
        pk['single_bulletin']=single
        data['binary']=[dict(model=k,**binary(y,v,rate)) for k,v in pk.items()]
        losses=np.column_stack([(z-y)**2 for z in [pk['entry'],single,np.full(len(y),rate)]])
        _,draw=block_scores(date,losses,28,20261219+100*int(t[1])+28)
        d=draw[:,1]-draw[:,0]
        data['against_bulletin']=gain_interval(d[0],d[1:],True)
        data['bss_interval']=np.quantile(1-draw[1:,0]/draw[1:,2],[.025,.975]).tolist()
        save(folder/'against_bulletin.csv',[data['against_bulletin']])
        save(folder/'binary.csv',data['binary'])
    if t=='D7':
        data['R1']=storm_alerts(sp[0],values,valid,thresholds,folder)
    if t=='D5':
        data['flare']=flare(sp[0],values,baseline,valid,bval,folder)
    if t=='D2':
        data['storms']=dst(ds,date,y,pk)
        save(folder/'storms.csv',data['storms'])
        data['risk']=[dict(model=k,n=len(y),positive=int((y<=-100).sum()),hits=int(((v<=-100)&(y<=-100)).sum()),
                      false_alarms=int(((v<=-100)&(y>-100)).sum()),**rank_metrics((y<=-100).astype(int),-v)) for k,v in pk.items()]
    if t=='D6':
        data['flux']=[dict(lead=int(h),n=int((panel==h).sum()),**{k:float(np.mean(abs(v[panel==h]-y[panel==h]))) for k,v in pk.items()}) for h in sorted(set(panel))]
        save(folder/'leads.csv',data['flux'])
    (folder/'evaluation.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n',encoding='utf8')
    present(data,folder)
    print(t,'paired evaluation:',folder/'evaluation.md')

def present(d,folder):
    t=d['task'];a=d['paired'];unit={'D1':'RMSE in nT','D2':'RMSE in nT','D3':'orbit-weighted RMSE in km/s','D6':'MAE in sfu'}.get(t,'Brier loss')
    text=[f"# {t} · {NAMES[t]}",f"{d['scheduled']:,} scheduled calls · {d['primary']:,} primary calls · {d['verified']:,} verified",
          f"**{unit}** fell by {a['gain']:.7g} relative to ridge." if a['gain']>0 else f"**{unit}** changed by {-a['gain']:.7g} relative to ridge (entry minus reference).",
          f"Entry {a['entry']:.7g} · Ridge {a['ridge']:.7g}. The paired 95% interval for ridge minus entry is [{a['lo']:.7g}, {a['hi']:.7g}]. Positive gains favor the entry.",
          'The interval includes zero. This comparison does not resolve a winner.' if a['lo']<=0<=a['hi'] else 'The entry has lower loss in this comparison.' if a['lo']>0 else 'Ridge has lower loss in this comparison.']
    if a['mde80_gain'] is not None:
        text.append(f"Estimated gain detectable at 80% power for this pair is {a['mde80_gain']:.7g}. This is a design estimate. Use the interval to assess the observed difference.")
    else:text.append("The resampled contrast has too little variation to estimate a detectable gain.")
    text.append("One comparison, conditional on fitted models. No adjustment for trying multiple entries. Use [paired.csv](paired.csv) to check block choices. D3 resamples orbits by direction.")
    def block(title,rows,cols):
        def render(v):return '—' if v is None else f'{v:.6g}' if isinstance(v,float) else str(v)
        text.append('## '+title)
        table=[' | '.join(cols),' | '.join(['---']*len(cols))]
        table+=[' | '.join(render(r[c]) for c in cols) for r in rows]
        text.append('\n'.join('| '+s+' |' for s in table))
    if 'binary' in d:
        block('Probability forecasts',d['binary'],['model','brier','bss','ap','roc_auc','tss','hss','hits','false_alarms'])
        text.append('BSS uses a constant trained on the training fold. AP integrates precision over recall steps. TSS and HSS use the training rate as an inclusive cutoff. See [binary.csv](binary.csv).')
        cmp=d['against_bulletin']
        text.append(f"Gain over a logistic calibration of the current bulletin is {cmp['gain']:.7g}, with a paired 95% interval [{cmp['lo']:.7g}, {cmp['hi']:.7g}]. The entry's BSS interval is [{d['bss_interval'][0]:.5g}, {d['bss_interval'][1]:.5g}]. This forecast comparator uses the training frequency for missing reports. Warning references below use their own fallback policies.")
    if 'R1' in d:
        r=d['R1'];block('Storms on the intact calendar',r['changes'],['reference','events','ref_hits','hits','added','lost','saved_h','u48_change'])
        text.append(f"Thresholds for the entry use {r['mode']}. The 24 h and 48 h cutoffs are {r['q24']:.7g} and {r['q48']:.7g}. A warning requires a strict exceedance. {r['paired_targets']} targets have both leads. {r['excluded_calls']} calls have no partner.")
        text.append('Native means Measurements. Combined means Fusion. Bulletin and Fusion share a fallback. Positive saved hours mean fewer false alarms. See [warnings.csv](warnings.csv) for rule checks and intervals. In [events.csv](events.csv), zero notice marks a miss.')
        block('Absolute warning value by test window',r['annual'],['year','service','events','hits','false_hours','u48'])
        text.append('Each timely hit earns 48 hours. Subtract three hours per distinct alerted negative interval. Silence scores zero. A gain over another service can still leave both below zero. Use [annual.csv](annual.csv) to change the credit per hit. The default rule allows any positive bin with 12 hours of notice and separates storms after three quiet hours.')
    if 'storms' in d:
        block('Minimum Dst within observed storm windows',d['storms'],['model','band','events','event_rmse','min_mae','unique_min_events','timing_mae_h'])
        block('Dst at or below −100 nT on the full grid',d['risk'],['model','positive','hits','false_alarms','ap','roc_auc'])
        text.append('Timing uses distinct minima on both trajectories. The windows are retrospective. Risk scores use negative predicted Dst.')
    if 'flare' in d:
        r=d['flare']
        text.append(f"## Flare days\n\nUsing {r['mode']}, the first three cycles detect {r['hits']} of {r['positive_days']} flare days. Relative to ridge the entry gains {r['extra']} and loses {r['lost']}, with {r['false_days']} false days versus {r['ridge_false_days']}. This is a D5 diagnostic. Use the R2 replay for option-level policies.")
    if 'flux' in d:block('Flux MAE by lead',d['flux'],['lead','n','entry','ridge'])
    text.append('Full output is in [evaluation.json](evaluation.json). The submitted CSV cannot describe backup behavior. Use the replay command for disruptions.')
    (folder/'evaluation.md').write_text('\n\n'.join(text)+'\n',encoding='utf8')
