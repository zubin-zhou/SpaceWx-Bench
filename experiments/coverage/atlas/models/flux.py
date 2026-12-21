from pathlib import Path
import sys,os,csv,datetime as dt,collections
E=Path(os.environ['REP'])/'experiments'
sys.path.insert(0,str(E/'validation'))
from radio import np,read,load_dataset,issue,stats,models
from spacewx.development import history as history_rows
def rows(p):
 with p.open(newline='') as f:return list(csv.DictReader(f))
def save(name,rs):
 with open(name+'.csv','w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rs[0]),lineterminator='\n');w.writeheader();w.writerows(rs)
def plus(s,n):
 return (dt.date.fromisoformat(s)+dt.timedelta(days=n)).isoformat()
def build():
 root=E/'radio/data'
 docs={r['doc']:r for r in rows(root/'documents.csv') if r['kind']=='RSGA' and r['status']=='ready'}
 reports={r['doc']:r for r in rows(root/'report.csv') if r['status']=='ready' and r['flux'] and float(r['flux'])>0}
 forecasts={(r['doc'],r['date']):float(r['flux']) for r in rows(root/'values.csv') if r['doc'] in docs and r['flux'] and float(r['flux'])>0}
 ready={};past={}
 for key,r in docs.items():
  when=r['origin']+'T23:00:00Z'
  if key in reports:past[r['origin']]=key
  if key in reports and max(r['eligible_utc'],r['archive_utc'],reports[key]['release'])<=when:
   assert reports[key]['date']==r['origin']
   assert r['origin'] not in ready
   ready[r['origin']]=key
 def x(date,h):
  lag=(h+3)//24
  key=ready.get(date);old=past.get(plus(date,-lag))
  if old and max(docs[old]['eligible_utc'],docs[old]['archive_utc'],reports[old]['release'])>date+'T23:00:00Z':old=None
  return [float(reports[key]['flux']) if key else np.nan,forecasts.get((key,plus(date,lag)),np.nan),float(reports[old]['flux']) if old else np.nan]
 old=sorted(set(k for k,*_ in issue("D6")[2]));assert len(old)==981
 live=set(old)
 check=0
 for r in read('D6','test'):
  if r['issue_utc'] not in live: continue
  d=r['issue_utc'][:10];h=int(r['lead_h'])
  a=x(d,h);b=[float(r[k] or 'nan') for k in ('current','forecast','prior')]
  assert np.allclose(a,b,equal_nan=True),(d,h,a,b)
  check+=1
 assert check==2943
 ok=lambda d:all(np.isfinite(x(d,h)[:2]).all() for h in (21,45,69))
 dates=[plus('2023-02-01',i) for i in range(331)]
 assert dates[-1]=='2023-12-28'
 sel=[d for d in dates if ok(d)]
 print('verified old calls',check,'new issues',len(sel),'/',len(dates),flush=True)
 daily={r['date']:float(r['flux']) for r in rows(root/'daily.csv') if r['primary']=='1' and r['flux']}
 for r in read('D6','verify'):
  if r['flux']:assert daily[r['target_utc'][:10]]==float(r['flux'])
 return old,sel,x,daily
if __name__=='__main__':
 old,sel,x,truth=build()
 parts=load_dataset('D6').split()
 assert max(r['label_copy_utc'] for r in history_rows() if '2021'<=r['target_utc'][:4]<='2022')<'2023-02-01'
 assert max(parts.val.target)[:10]<min(sel)<max(sel)<min(parts.test.issue)[:10]
 current={}
 for a in [parts.train,parts.val,parts.test]:
  for i,v in zip(a.issue,a.x[:,0]):assert np.isclose(current.setdefault(i[:10],v),v,equal_nan=True)
 hist_new={plus(sel[0],j):x(plus(sel[0],j),21)[0] for j in range(-27,331)}
 pred={};choices=[]
 for h in [21,45,69]:
  def data(a,sel0=False):
   idx=np.flatnonzero((a.x[:,-1]==h)&np.isfinite(a.x[:,:2]).all(1))
   if sel0:
    look={a.issue[i]:i for i in idx};idx=np.array([look[i] for i in old])
   return a.x[idx,:3],[s[:10] for s in a.issue[idx]],None if a.y is None else a.y[idx]
  tr,va,test=data(parts.train),data(parts.val),data(parts.test,True)
  new=(np.array([x(d,h) for d in sel]),sel,None)
  def feature(u,long,add,hist):
   a,dates,_=u;v=a[:,[0,2]+[1]*add]
   if not long:return v
   return np.c_[v,[[hist.get(plus(d,-j),np.nan) for j in range(1,28)] for d in dates]]
  for long in [0,1]:
   for add in [0,1]:
    a,b,t,e=[feature(u,long,add,hist_new if u is new else current) for u in [tr,va,test,new]]
    for model in ['ridge','hist','hist_delta','mlp','mlp_delta']:
     fits=[(np.mean(abs(w-va[2])),k,z) for k,w,z in models(model,[a,b,np.vstack([t,e])],tr[2])]
     err,pick,z=min(fits,key=lambda u:u[:2])
     choices.append(dict(model=model,lead=h,long=long,added=add,pick=pick,validation=err))
     pred[model,h,long,add]=z
  print('sealed forecasts',h,flush=True)
 save('flux_fits',choices)
 refs=rows(E/'validation/results/radio.csv');summary=[];days=[]
 for name,dates,cut in [('original',[s[:10] for s in old],0),('2023',sel,len(old))]:
  for model in ['ridge','hist','hist_delta','mlp','mlp_delta']:
   diff=[[],[]]
   for h in [21,45,69]:
    y=np.array([truth[plus(d,(h+3)//24)] for d in dates])
    for j in [0,1]:
     g0,g1=[abs(y-pred[model,h,j,k][cut:cut+len(y)]) for k in [0,1]]
     diff[j].append(g0-g1)
     if name=='original':
      r,=[r for r in refs if r['model']==model and r['history']==['short','long'][j] and r['lead']==str(h)]
      assert abs(g0.mean()-float(r['without']))<1e-6 and abs(g1.mean()-float(r['with_forecast']))<1e-6,(r,g0.mean(),g1.mean())
   for ix,h in enumerate([21,45,69,'all']):
    a,b=[q[ix] if h!='all' else np.mean(q,0) for q in diff]
    for rec in stats('attenuation',dates,a-b):summary.append(dict(period=name,model=model,lead=h,short=a.mean(),long=b.mean(),**rec))
    if h=='all':
     days.extend(dict(period=name,model=model,date=d,short=i,long=j) for d,i,j in zip(dates,a,b))
 save('flux',summary);save('flux_days',days)
