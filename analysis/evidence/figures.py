"""Rebuild the seven data graphics with ReportLab. Input tables accompany this script."""
from pathlib import Path
import csv
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from reportlab.pdfbase.pdfmetrics import stringWidth, registerFont
from reportlab.pdfbase.ttfonts import TTFont
import reportlab
# ReportLab distributes both faces with the renderer. Preserve the label slots
# across platforms and embed subsets so that offline readers see the same text.
fonts=Path(reportlab.__file__).parent/'fonts'
for face,file in [('Vera','Vera.ttf'),('VeraBold','VeraBd.ttf')]:
 registerFont(TTFont(face,str(fonts/file)))
root=Path(__file__).resolve().parent
figs=root.parents[1]/'figures/v7'
figs.mkdir(exist_ok=True,parents=True)
navy='#153247';teal='#006D65';rust='#A33819';gray='#41576B';line='#B0C0CA';lt='#E8F0F2';lg='#DBF1EA';lr='#FBE9DE';white='#FFFFFF'
def data(k):return list(csv.DictReader((root/(k+'.csv')).open(encoding='utf-8-sig')))
def start(name,w,h):
 global c,W,H
 W=w;H=h
 c=Canvas(str(figs/(name+'.pdf')),pagesize=(w,h),invariant=1,initialFontName='Vera')
 c.setTitle(name+' | SpaceWx-Bench')
def txt(x,y,s,size=8.4,col=navy,b=False,a='l'):
 f='Helvetica-Bold' if b else 'Helvetica'
 w=stringWidth(s,f,size); l=x-{'c':.5,'r':1,'l':0}[a]*w
 assert l>=-.1 and l+w<=W+.1 and y>=1,(s,l,w,y)
 face='VeraBold' if b else 'Vera'
 width=stringWidth(s,face,size)
 if width:
  c.saveState()
  c.translate(l,y)
  c.scale(w/width,1)
  c.setFillColor(HexColor(col))
  c.setFont(face,size)
  c.drawString(0,0,s)
  c.restoreState()
def bar(x,y,w,h,col):
 c.setFillColor(HexColor(col));c.rect(x,y,w,h,stroke=0,fill=1)
def ln(x,y,x1,y1,col=line,v=.7):
 c.setLineWidth(v);c.setStrokeColor(HexColor(col));c.line(x,y,x1,y1)
def dot(x,y,r,col):
 c.setFillColor(HexColor(col));c.circle(x,y,r,stroke=0,fill=1)
def ci(x,y,l,r,k):
 ln(l,y,r,y,k,1.4)
 for t in [l,r]:ln(t,y-3,t,y+3,k,1)
 dot(x,y,3,k)
def finish():c.showPage();c.save()
def onsets():
 from collections import Counter
 events=[r for r in csv.DictReader((root.parent/'history/data/notice.csv').open(encoding='utf-8-sig')) if r['rule']=='any']
 counts=Counter((int(r['Q_Ridge_B'])>0,int(r['Q_Ridge_R'])>0) for r in events)
 added=Counter(int(r['Q_Ridge_R']) for r in events if int(r['Q_Ridge_R']) and not int(r['Q_Ridge_B']))
 example=next(r for r in events if r['onset']=='2025-04-21T12:00:00Z')
 assert (int(example['Q_Ridge_B']),int(example['Q_Ridge_R']))==(0,48)
 assert len(events)==104 and sum(added.values())==17 and sum(n for h,n in added.items() if h>24)==12
 start('onsets',243,151)
 bar(0,101,243,50,lt)
 txt(6,138,'19 APR 2025   /   12:00',8.3,navy,1)
 txt(237,138,'21 APR   /   12:00 UTC',8.3,navy,1,'r')
 ln(9,126,234,126,teal,1.35)
 bar(98,119,47,15,teal);txt(121.5,123,'48 h',9,white,1,'c')
 for x in [9,234]:dot(x,126,3.1,teal)
 txt(6,108,'History alerts',8.9,teal,1);txt(237,108,'Storm begins',8.9,navy,1,'r')
 for i,(label,idx,co) in enumerate([('Both',(1,1),navy),('History only',(0,1),teal),('Bulletin only',(1,0),rust),('Neither',(0,0),gray)]):
  x=30.5+60.7*i
  txt(x,87,label,8.1,co,1,'c')
  txt(x,71,str(counts[idx]),12,co,1,'c')
 ln(0,65,243,65)
 txt(2,52,'Notice for the 17 storms only History caught',8.6,navy,1)
 for i,h in enumerate(sorted(added)):
  x=24+48.5*i
  for j in range(added[h]):dot(x+(j%3-1)*9,27+9*(j//3),3.6,teal if h>24 else gray)
  txt(x,9,str(h)+' h',8.6,navy,1,'c')
 finish()
def res():
 start('resolution',240,149)
 rows=[r for r in data('power') if r['group']=='open' and r['days'] in ('0','28')]
 assert len(rows)==7
 txt(0,138,'Open comparison',8.6,navy,1);txt(239,138,'Gap / detectable gain',8.6,navy,1,'r')
 for i,r in enumerate(rows):
  y=119-16*i
  ratio=float(r['margin'])/float(r['mde80'])
  k=teal if r['task']=='D6' else gray
  txt(0,y,r['task']+'   '+['Field','Dst','Speed','Kp updates','Flares','Flux','Kp fusion'][i],8.6,navy)
  bar(73,y,130,6,lt);bar(73,y,110*ratio,6,k)
  txt(238,y,'%.2f'%ratio,8.6,k,1,'r')
 c.setDash(2,2);ln(183,18,183,129,navy,.9);c.setDash()
 for n in (0,.5,1):txt(73+110*n,5,str(n),8.1,gray,0,'c')
 finish()
def dst():
 start('dst',240,110)
 z,=[r for r in data('event_scores') if r['model']=='LightGBM' and r['period']=='all' and r['sample']=='strong']
 x=lambda u:7+(u+35)*5.6
 for n in [-30,-20,-10,0,5]:
  ln(x(n),20,x(n),92,navy if not n else line,.8 if not n else .4)
  txt(x(n),6,str(n),8.2,gray,0,'c')
 for j,(s,k) in enumerate([('Mean within-storm RMSE','event_rmse'),('Absolute error in the minimum','min_mae')]):
  y=78-46*j
  g,l,u=[float(z[k+'_'+t]) for t in ['gain','lo','hi']]
  bar(0,y+11,240,18,lt)
  txt(5,y+17,s,8.6,navy,1);txt(235,y+17,'%+.2f nT'%g,8.7,[teal,rust][j],1,'r')
  ci(x(g),y,x(l),x(u),[teal,rust][j])
 finish()
def reliability():
 start('reliability',241,132)
 bins=list(csv.DictReader((root.parent/'matched/results/r1_bins.csv').open(encoding='utf8')))
 for j,key in enumerate(['Always_cal','Bulletin','Combined']):
  x=18+j*76
  txt(x+31,122,['Measurements','Bulletin','Fusion'][j],8.4,navy,1,'c')
  for n in [0,20,40]:
   ln(x,25+2.18*n,x+62,25+2.18*n)
   if not j:txt(x-4,22+2.18*n,str(n),7.6,gray,0,'r')
  for n in [0,6,12]:txt(x+5.15*n,14,str(n),7.6,gray,0,'c')
  ln(x,25,x+62,25+12*2.18,gray,.9)
  for r in bins:
   if r['lead']==r['year']=='both' and r['model']==key:
    dot(x+float(r['forecast'])*515,25+218*float(r['observed']),2.4,[navy,rust,teal][j])
 txt(124,2,'Mean forecast probability (%)',8,navy,0,'c')
 finish()

def inputs():
 start('inputs',508,85)
 for i,(x,w,label,b1,b2,b3) in enumerate([
 (0,110,'01   Sources','Observations','Issued outlooks','Earlier editions'),
 (127,114,'02   At each deadline','Keep every target','Order eligible files','Retain missing inputs'),
 (258,117,'03   Seven tasks','D1–3    Measurements','D4–5    Updates','D6–7    Joint forecasts'),
 (392,116,'04   Three replays','D7 to R1    Storms','D5 to R2    Flare days','D6 to R3    Radio flux')]):
  bar(x,19,w,66,lt if i<3 else lg)
  bar(x,67,w,18,navy if i<3 else teal)
  txt(x+6,73,label,8.7,white,1)
  for j,row in enumerate((b1,b2,b3)):txt(x+6,55-14*j,row,8.5)
  if i:
   ln(x-14,49,x-3,49,teal,1.35)
   for dy in [-3,3]:ln(x-6,49+dy,x-3,49,teal,1.35)
 txt(2,5,'Compare models on the same targets',8.7,navy,1)
 txt(254,5,'Change one input at a time',8.7,navy,1,'c')
 txt(505,5,'Replay shared file loss',8.7,teal,1,'r')
 finish()

def information():
 start('information',508,197)
 bar(0,178,W,19,navy)
 for x,t,p in [(5,'Added input','l'),(113,'Panel','l'),(176,'Loss unit','l'),(270,'Ridge','r'),(317,'Tree','r'),(403,'Tree − ridge   [95% interval]','c'),(501,'Adj. p','r')]:txt(x,184,t,8.4,white,1,p)
 labels=['Plasma and field','Solar wind','Longer history','Kp updates','Flare updates','Flux outlook','Kp outlook']
 panels=['Wind','Dst','to SolO','to PSP','2025','2026','2025','2026','21 h','45 h','69 h','2025','2026']
 rows=[r for r in data('interaction') if int(r['span'])==28]
 assert len(rows)==13
 prev=''
 for j,r in enumerate(rows):
  d=r['task'];k=int(d[-1]);y=166-j*13.4
  if k%2:bar(0,y-3.3,508,13.3,'#F0F4F6')
  if d!=prev:
   txt(5,y,d,8.5,navy,1);txt(23,y,labels[k-1],8.3)
   ln(0,y+10.1,508,y+10.1,line,.42)
  prev=d
  txt(113,y,panels[j],8.4,gray)
  factor=1000 if r['metric']=='Brier' else 1
  txt(176,y,'Brier × 1,000' if factor==1000 else ('nT' if k<3 else 'km/s' if k==3 else 'sfu'),8.1,gray)
  def term(f):return ('%+.3f'%(factor*float(r[f]))).replace('-','−')
  for x,f in [(270,'ridge'),(317,'tree')]:
   good=float(r[f])>0
   bar(x-42,y-2.95,46,12.4,lg if good else lr);txt(x,y,term(f),8.35,teal if good else rust,1,'r')
  strong=float(r['adjusted'])<=.05
  txt(367,y,term('gain'),8.35,navy,strong,'r')
  txt(376,y,'['+term('lo')+', '+term('hi')+']',8.25,navy,strong)
  txt(501,y,'%.4f'%float(r['adjusted']),8.35,teal if strong else gray,strong,'r')
 finish()

def events():
 # Net hours for each fixed service relative to Bulletin. Keep credits on a linear scale.
 with (root.parent/'history/data/services.csv').open(encoding='utf-8-sig') as f:
  r={x['arm']:(int(x['hits']), int(x['false_h'])) for x in csv.DictReader(f)
     if (x['rule'],x['product'],x['family'],x['year'])==('any','Q','Ridge','all')}
 def gain(arm,v):
  h,f=r[arm]; hb,fb=r['B']
  return (h-hb)*v-(f-fb)
 h,f=r['R'];h2,f2=r['SR']
 cut=(f-f2)/(h-h2)
 assert cut==18 and gain('R',cut)==gain('SR',cut)==147
 assert gain('R',48)==597 and gain('SR',48)==387
 assert all(r['SR'][0]>r[a][0] and r['SR'][1]<r[a][1] for a in ('B','S'))
 start('events',243,154)
 def X(v):return 27+152*v/48
 def Y(v):return 51+v*.132
 bar(0,137,W,17,lt)
 txt(5,142,'Gain over Bulletin (hours)',8.65,navy,1)
 for y in [0,200,400,600]:
  ln(27,Y(y),179,Y(y),gray if y==0 else line,.65 if y==0 else .36)
  txt(21,Y(y)-2.5,str(y),7.85,gray,0,'r')
 for v in [0,12,18,24,36,48]:
  ln(X(v),31,X(v),34,gray,.5)
  txt(X(v),22,str(v),8.05,navy if v==18 else gray,v==18,'c')
 ln(27,34,179,34,line,.5)
 c.setDash(2,2)
 ln(X(cut),34,X(cut),Y(147),gray,.85)
 c.setDash()
 for a,name,col in [('SR','Both additions',rust),('R','History',teal)]:
  y=Y(gain(a,48))
  if a=='SR':c.setDash(4,1.75)
  ln(X(0),Y(gain(a,0)),X(48),y,col,1.65)
  c.setDash()
  dot(X(48),y,2.3,col)
  txt(185,y-2,name,7.95,col,1)
  txt(185,y-12,'+%d h'%gain(a,48),8.25,col,1)
 dot(X(cut),Y(147),3.35,white);dot(X(cut),Y(147),2.3,navy)
 ln(72,94,X(cut)-1.4,Y(147)+4,navy,.65)
 txt(32,108,'Equal gain',8,navy,1)
 txt(32,98,'at 18 h',8.1,navy,1)
 txt(121.5,5,'False hours accepted per extra hit',8.35,navy,1,'c')
 finish()

if __name__=='__main__':
 for f in (onsets,res,inputs,events,dst,information,reliability):f()
