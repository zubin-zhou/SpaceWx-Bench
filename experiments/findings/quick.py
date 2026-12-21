"""Compare two precomputed R1 services. Requires only Python 3.9+."""
import csv,hashlib,argparse,sys
from pathlib import Path
folder=Path(__file__).resolve().parent
here=folder.parents[1]
def load(key):
 with (folder/key).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def value(r,c,gap=False):
 pre='gap_' if gap else ''
 h,f=(int(r[pre+n]) for n in ('H','F'))
 return c*h-f if c else h
def get(year,a,b,c):
 rows={r['name']:r for r in load('gap_models.csv') if r['year']==year}
 metric='U'+str(c) if c else 'H'
 q,=[v for v in load('bounds.csv') if v['year']==year and v['metric']==metric and {a,b}=={v['a'],v['b']}]
 sign=1 if a==q['a'] else -1
 lo,hi=sorted(int(q[k])*sign for k in ['low','high'])
 full,gap=[value(rows[a],c,g)-value(rows[b],c,g) for g in (False,True)]
 if not (lo<=full<=hi and full==sign*int(q['intact'])):raise ValueError('inconsistent results')
 return full,gap,lo,hi
def main():
 ap=argparse.ArgumentParser(description=__doc__)
 names=sorted({r['name'] for r in load('gap_models.csv')})
 ap.add_argument('--year',choices=['2025','2026'],default='2025')
 ap.add_argument('--a',choices=names,default='tree')
 ap.add_argument('--b',choices=names,default='invert')
 ap.add_argument('--cost',type=int,choices=[0,12,24,48,96,192],default=48,help='hours credited per timely hit. 0 selects hits alone')
 ap.add_argument('--verify',action='store_true')
 x=ap.parse_args()
 if x.a==x.b:ap.error('Choose two different services.')
 if x.verify:
  entries=(here/'experiments/support/SHA256SUMS').read_text(encoding='utf8').splitlines()
  for line in entries:
   file=here/line[66:]
   if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest()!=line[:64]:ap.error('Checksum failed for '+line[66:])
  print('Verified',len(entries),'listed files.')
 r=get(x.year,x.a,x.b,x.cost)
 print('R1',x.year,'|',x.a,'minus',x.b,'|',('utility in hours at '+str(x.cost)+' h/hit') if x.cost else 'timely hits')
 print('Intact %+d | Actual slot deletion %+d | Shared stress [%+d, %+d]'%r)
 print('Positive favors',x.a+'.','Stress allows up to 5% of files in at most two runs.')
 print('The recorded gap pattern is evaluated separately. Open docs/reports/Explore.html for all services.')
if __name__=='__main__':main()
