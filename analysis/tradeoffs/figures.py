"""Recreate Figures 1 through 4. Pass the output directory as the first argument."""
from pathlib import Path
import csv, sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
plt.rcParams.update({'pdf.fonttype':42,'font.family':'DejaVu Sans','text.color':'#152f49'})
dest=Path(sys.argv[1]);dest.mkdir(parents=True,exist_ok=True)
ink='#173550'; slate='#405c74'; teal='#00786b'; pale='#e2f3ef'; ice='#e1ebf2'; rust='#ab4328'; rule='#c0d0dc'
def start(w,h):
 global fig,ax
 fig=plt.figure(figsize=(w/72,h/72))
 ax=fig.add_axes([0,0,1,1]);ax.set(xlim=(0,w),ylim=(h,0));ax.axis('off')
def t(x,y,s,size=8,b=False,c=ink,a='left'):
 ax.text(x,y,s,fontsize=size,va='center',ha=a,weight='bold' if b else 'normal',color=c)
def ln(x,y,u,v,c=rule,lw=.7,ls='-'):
 ax.plot([x,u],[y,v],c=c,lw=lw,ls=ls,solid_capstyle='butt')
def box(x,y,w,h,c):
 ax.add_patch(Rectangle((x,y),w,h,color=c,lw=0))
def arrow(x,y,u,v,c=slate):
 ax.annotate('',(u,v),(x,y),arrowprops=dict(arrowstyle='-|>',color=c,linewidth=.9,mutation_scale=8,shrinkA=0,shrinkB=0))
def save(n):
 fig.savefig(dest/(n+'.pdf'),metadata={'CreationDate':None});plt.close(fig)
start(243,75)
for x,s,c in [(1,'First hit per storm',teal),(144,'Repeat hits',ice)]:
 box(x,3,8,8,c);t(x+12,7,s,8.3,True,teal if c==teal else slate)
for y,n,v in [(19,'Bulletin',29),(46,'History',38)]:
 t(0,y+10,n,8.7,True)
 w=188*v/63
 box(54,y,188,20,ice);box(54,y,w,20,teal)
 t(54+w/2,y+10,str(v)+' storms',8.6,True,'white','center')
 t(148+w/2,y+10,str(63-v)+' repeats',8.4,True,ink,'center')
ln(54+188*29/63,39,54+188*29/63,46,teal,1,(0,(1.5,1.5)))
ln(54+188*38/63,39,54+188*38/63,46,teal,1,(0,(1.5,1.5)))
save('coverage')

# Schedule labels denote UTC bulletin slots. Branches map forecast calls, not observed alerts.
start(504,92)
for x,s in [(1,'NOAA bulletin slot'),(137,'D7   Forecast deadline'),(274,'30 Oct   Target intervals'),(414,'R1   Coverage')]:
 t(x,7,s,8.3,True)
ln(0,16,504,16,ink,1)
for y,date,h,c,bg in [(32,'28 Oct',48,ink,ice),(59,'29 Oct',24,teal,pale)]:
 box(1,y-10,103,20,bg);t(52,y,date+'   00:30',8.8,True,c,'center')
 arrow(105,y,129,y,c)
 t(136,y,str(h)+' h',8.6,True,c)
 for k in range(2):
  x=166+k*44;box(x,y-9,40,18,bg);t(x+20,y,['09:00','12:00'][k],8.2,True,c,'center')
 arrow(251,y,268,y,c)
 for k in range(2):
  x=272+k*61;box(x,y-9,58,18,bg);t(x+29,y,['09–12','12–15'][k],8.5,True,c,'center')
 ln(392,y,401,y,ink,1)
ln(401,32,401,59,ink,1);arrow(401,45.5,412,45.5,ink)
t(417,36,'One storm',10,True,teal);t(417,50,'Count at most',8.1);t(417,60,'one timely hit',8.1)
ln(0,74,504,74)
t(1,84,'Remove the 28 Oct file',8.1,True)
t(134,84,'Both 48 h calls fall back. Both 24 h calls still use the 29 Oct file.',8.3)
save('inputs')

start(240,144)
t(1,7,'Open comparison',8.4,True);t(239,7,'Gap / detectable gap',8.1,True,ink,'right')
ln(0,16,240,16,ink,.9)
for i,(nm,v) in enumerate(zip(['Field','Dst','Speed','Kp updates','Flares','Flux','Kp fusion'],[.88,.13,.90,.49,.28,1.06,.42])):
 y=27+15*i;col=teal if v>1 else slate
 if v>1:box(0,y-7,240,14,pale)
 t(1,y,'D'+str(i+1),8,True,col);t(21,y,nm,8.1,v>1,col)
 ln(78,y,204,y,ice,3);ln(78,y,78+v*111,y,col,3.2)
 ax.plot(78+v*111,y,'o',ms=5.6,color=col,mec='white',mew=.55)
 t(239,y,format(v,'.2f'),8.3,True,col,'right')
ln(189,18,189,126,ink,.85,(0,(2,1.8)))
for i in [0,.5,1]:t(78+111*i,135,str(i),8,i==1,ink,'center')
save('resolution')

start(504,192)
with (Path(__file__).resolve().parents[1]/'history/data/interaction.csv').open() as f:
 rows=[r for r in csv.DictReader(f) if r['span']=='28']
assert len(rows)==13
for x,s,a in [(1,'Added input','left'),(99,'Panel','left'),(142,'Unit','left'),(228,'Ridge','right'),(268,'Tree','right'),(316,'Tree − ridge','center'),(385,'95% interval','center'),(437,'0','center'),(501,'Adj. p','right')]:
 t(x,8,s,7.9,True,ink,a)
ln(0,17,504,17,ink,1)
labels=['Plasma + field','Solar wind','History length','Kp updates','Flare updates','Flux outlook','Kp outlook']
units=['nT','nT','km/s','Brier × 10³','Brier × 10³','sfu','Brier × 10³']
panels=['Wind','Dst','to SolO','to PSP','2025','2026','2025','2026','21 h','45 h','69 h','2025','2026']
def fmt(v):return f'{v:+.3f}'.replace('-','−')
for i,r in enumerate(rows):
 k=int(r['task'][1])-1; y=24+13.15*i
 first=i==0 or rows[i-1]['task']!=r['task']
 if k%2==0:box(0,y-6.55,504,13.1,'#f0f5f8')
 if first:
  if i:ln(0,y-6.55,504,y-6.55,rule,.55)
  t(1,y,r['task'],7.8,True);t(20,y,labels[k],7.8,True);t(142,y,units[k],7.65,False,slate)
 t(99,y,panels[i],7.85)
 factor=1000 if r['metric']=='Brier' else 1
 a,b,g,l,h=[float(r[m])*factor for m in ('ridge','tree','gain','lo','hi')]
 p=float(r['adjusted']);strong=p<.05
 for x,v in [(228,a),(268,b)]:
  t(x,y,fmt(v),7.85,False,teal if v>0 else rust,'right')
 t(322,y,fmt(g),7.85,strong,ink,'right')
 t(331,y,'['+fmt(l)+', '+fmt(h)+']',7.75,False,slate)
 scale=20/[.25,1,8,14,4,3,2][k];mid=437
 ln(mid,y-6.4,mid,y+6.4,'#8aa1b2',.75)
 c=teal if strong else slate
 ln(mid+l*scale,y,mid+h*scale,y,c,1.25)
 ax.plot(mid+g*scale,y,marker='D' if strong else 'o',ms=4,mec=c,mew=.8,mfc=c if strong else 'white')
 t(501,y,f'{p:.4f}',7.9,strong,c,'right')
ln(0,189,504,189,ink,.9)
save('information')
