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
def june():
 start('june',240,134)
 ex=next(r for r in data('example') if r['target_utc']=='2026-06-05T15:00:00Z' and float(r['bulletin_kp'])>4)
 assert float(ex['latest'])==.07445807691247412
 bar(0,116,240,18,lt)
 txt(6,122,'4 JUNE 2026',8.4,navy,1);txt(234,122,'All times UTC',8.2,gray,0,'r')
 ln(8,106,8,84,teal,1.1)
 for y,t,m in [(103,'12:30','NOAA issues its Kp outlook'),(88,'15:00','Models forecast the next day at 15:00')]:
  dot(8,y+2.8,2.9,teal);txt(17,y,t,8.5,teal,1);txt(50,y,m,8.6)
 txt(69,71,'Probability',8,gray,1);txt(128,71,'Threshold',8,gray,1)
 for i,(s,k,q,tag) in enumerate([('Bulletin','latest',.07445807691247412,'No alert'),('Fusion','both',.07448249508331978,'Alert')]):
  y=57-i*15
  bar(16,y-4,224,14,lg if i else lt)
  txt(21,y,s,8.6,navy,1)
  txt(69,y,'%.4f%%   %s   %.4f%%'%(float(ex[k])*100,'>' if i else '=',100*q),8.6)
  txt(230,y,tag,8.6,teal if i else gray,1,'r')
 ln(8,84,8,14,teal,1.1);dot(8,15,3,teal)
 txt(17,24,'5 JUNE   /   12:00',8.4,navy,1)
 txt(17,8,'Storm begins',9,navy,1);txt(235,8,'21 hours of notice',10,teal,1,'r')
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
def inputs():
 start('inputs',506,95)
 for i,ref in enumerate(['Native','Bulletin']):
  left=260*i
  txt(left+1,84,['(a)  Add the outlook to measurements','(b)  Add measurements to the outlook'][i],10,navy,1)
  txt(left+1,69,'Brier gain in millionths',8.5,gray)
  x0=left+56
  lo,hi=([0,3200] if not i else [-40,0])
  def x(t):return x0+142*(t-lo)/(hi-lo)
  for n in ([0,1000,2000,3000] if not i else [-40,-30,-20,-10,0]):
   ln(x(n),18,x(n),61,navy if n==0 else line,.85 if n==0 else .45)
   txt(x(n),5,str(n),8.3,gray,0,'c')
  for j,fam in enumerate(['ridge','logit']):
   y=51-j*23
   z,=[r for r in data('effects') if r['family']==fam and r['fit']=='all' and r['lead']=='24' and r['year']=='pooled' and r['entry']=='Combined' and r['reference']==ref]
   txt(left+1,y-3,['Ridge','Logistic'][j],9)
   g,l,u=[float(z[t])*1e6 for t in ('gain','lo','hi')]
   ci(x(g),y,x(l),x(u),[teal,rust][i])
   txt(left+245,y-3,'%+.1f'%g,8.9,[teal,rust][i],1,'r')
 ln(252,5,252,94,line,.6);finish()
def events():
 start('events',240,130)
 for x,t in zip((0,108,161,216),['Reference','Lost','Shared','Gained']):
  txt(x,119,t,8.6,gray,1,'c' if x else 'l')
 for j,m in enumerate(['Native','Bulletin']):
  r,=[r for r in data('warnings') if r['family']=='V6' and r['quiet_h']=='3' and r['match']=='any' and r['year']=='pooled' and r['baseline']==m]
  y=99-20*j
  txt(0,y,['Measurements','Bulletin'][j],8.7,navy,1)
  for x,k,col,bg in zip([108,161,216],['lost','shared','added'],[rust,navy,teal],[lr,lt,lg]):
   bar(x-24,y-4,48,16,bg);txt(x,y,r[k],9.8,col,1,'c')
 ln(0,69,240,69)
 txt(0,55,'Fusion versus Bulletin',8.8,navy,1)
 txt(238,55,'Notice gained or lost',8.3,gray,0,'r')
 hits=[r for r in data('onsets') if r['family']=='V6' and r['match']=='any' and r['quiet_h']=='3' and (int(r['Combined'])>0)!=(int(r['Bulletin'])>0)]
 assert len(hits)==3
 for j,r in enumerate(hits):
  y=38-j*16;d=int(r['Combined'])-int(r['Bulletin']);k=teal if d>0 else rust
  txt(0,y,r['onset'][:10],8.7);v=138
  bar(min(v,v+d*1.48),y,abs(d)*1.48,6,k)
  txt(238,y,'%+d h'%d,8.7,k,1,'r')
 ln(v,3,v,49,gray)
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
def information():
 start('information',241,137)
 txt(2,127,'Input added',8.4,navy,1)
 txt(104,127,'Panels in order',8.2,navy,1)
 txt(188,127,'Ridge',8.1,navy,1,'c')
 txt(223,127,'Tree',8.1,navy,1,'c')
 labels=[('Field and plasma','Wind'),('Solar wind','Dst'),('Longer history','to SolO / PSP'),('Kp updates','2025 / 2026'),('Flare updates','2025 / 2026'),('Flux outlook','21 / 45 / 69 h'),('Kp outlook','2025 / 2026')]
 matrix=data('inputs')
 for i,(name,panel) in enumerate(labels):
  y=110-15*i
  if i%2==0:bar(0,y-3.6,166,14,lt)
  task='D'+str(i+1)
  txt(2,y,task,8.1,navy,1)
  txt(20,y,name,8.1,navy)
  txt(104,y,panel,8.1,gray)
  values=[r for r in matrix if r['task']==task]
  for x,m in [(188,'ridge'),(223,'tree')]:
   for j,r in enumerate(values):
    pos=x+11*(j-(len(values)-1)/2)
    gain=float(r['info_'+m+'_gain'])>0
    col=teal if gain else rust
    dot(pos,y+2.8,4.8,col)
    ln(pos-2.6,y+2.8,pos+2.6,y+2.8,white,1)
    if gain:ln(pos,y+.2,pos,y+5.4,white,1)
 for x,gain,label in [(3,True,'Lower loss'),(78,False,'Higher loss')]:
  pos=x+3
  dot(pos,5,4.6,teal if gain else rust)
  ln(pos-2.6,5,pos+2.6,5,white,1)
  if gain:ln(pos,2.5,pos,7.5,white,1)
  txt(pos+9,2,label,8,navy,1)
 finish()
if __name__=='__main__':
 for f in (june,res,inputs,events,dst,information,reliability):f()
