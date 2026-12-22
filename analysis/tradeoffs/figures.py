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

# Figure 2. Shared protocol, the three source tasks for replay, and one R1 case.
start(504,157)
# A single clock rule applies to each task's registered forecast calendar.
box(0,0,504,19,ink)
t(10,9.5,'Fix the forecast calendar',8.35,True,'white')
arrow(135,9.5,151,9.5,'white')
t(161,9.5,'Select inputs by the issue deadline',8.35,True,'white')
arrow(333,9.5,349,9.5,'white')
t(359,9.5,'Score every verified target',8.35,True,'white')
for x,end,label in [(0,206,'Seven forecast tasks'),(227,344,'Three decision replays'),(369,504,'Exact paired comparison')]:
 t(x+1,30,label,8.85,True)
 ln(x,38,end,38,ink,.85)
box(0,42,103,55,'#f0f5f8')
for i,label in enumerate(['Field strength','Dst index','Wind speed','Kp updates']):
 y=49+13.5*i
 t(5,y,'D'+str(i+1),8.1,True,ink)
 t(25,y,label,8.1,False,ink)
for i,(task,name,replay,target) in enumerate([('D7','Kp fusion','R1','Storm warnings'),('D5','X1+ flares','R2','Flare days'),('D6','Radio flux','R3','Flux errors')]):
 y=50.5+19*i
 co=teal if i==0 else ink
 bg=pale if i==0 else '#f0f5f8'
 for x,end,code,label in [(108,206,task,name),(227,344,replay,target)]:
  box(x,y-8.5,end-x,17,bg)
  t(x+5,y,code,8.3,True,co)
  t(x+25,y,label,8.15,i==0,co)
 arrow(208,y,225,y,co)
 ln(345,y,353,y,slate,.9)
ln(353,50.5,353,88.5,slate,.9)
arrow(353,69.5,367,69.5,slate)
box(369,42,135,55,'#eef4f8')
t(436.5,50,'Remove the same files',8.1,True,ink,'center')
t(436.5,61,'Apply each fallback',8,False,slate,'center')
arrow(436.5,67,436.5,74,teal)
t(436.5,80,'Dynamic program',8.25,True,teal,'center')
t(436.5,91,'Min/max gap and lost files',7.95,False,ink,'center')
# The same bulletin drives two issue times on each date.
ln(0,103,504,103,rule,.8)
for x,label in [(1,'NOAA file (UTC)'),(104,'D7 lead'),(166,'09:00 target'),(238,'12:00 target'),(335,'R1   Storm on 30 Oct 2025')]:
 t(x,112,label,8.15,True,teal if x==335 else ink)
for i,(d,lead,flags) in enumerate([('28 Oct   00:30','48 h',('First alert','Repeat')),('29 Oct   00:30','24 h',('No alert','No alert'))]):
 y=129+i*18
 c,bg=(teal,pale) if i==0 else (slate,ice)
 box(0,y-8,83,16,bg);t(41.5,y,d,8.1,True,c,'center')
 arrow(85,y,100,y,c)
 t(107,y,lead,8.3,True,c)
 arrow(139,y,159,y,c)
 for xpos,flag in zip([166,238],flags):t(xpos,y,flag,8.25,i==0,c)
 ln(294,y,307,y,slate,.85)
ln(307,129,307,147,slate,.85)
arrow(307,138,328,138,slate)
t(335,129,'History warns 48 h ahead',8.55,True,teal)
t(335,147,'Without the 28 Oct file, no warning.',8.1,False,ink)
save('inputs')

# Figure 3. Use the observed gap and the nominal pairwise power calculation.
# A change in the runner-up can change both quantities.
from math import isclose

summary = Path(__file__).resolve().parents[1] / 'roster' / 'summary.csv'
pairs = {}
with summary.open(encoding='utf8', newline='') as f:
    for row in csv.DictReader(f):
        task = row['task']
        if row['days'] != ('0' if task == 'D3' else '28'):
            continue
        key = task, row['roster']
        ratio = float(row['gap']) / float(row['mde'])
        if key in pairs or not isclose(ratio, float(row['ratio'])):
            raise ValueError(f'Check pair or ratio for {key}')
        pairs[key] = ratio, int(row['entries'])

start(240, 117)
fixed, expanded = '#204769', '#00766b'
t(1, 6, 'Task', 7.5, True)
t(101, 6, 'Gap / detectable gain', 7.25, True, ink, 'center')
t(101, 16, 'at 80% power', 7.1, False, slate, 'center')
for name, count, x, color in [('fixed', 87, 174, fixed), ('expanded', 120, 218, expanded)]:
    if sum(n for (task, ro), (_, n) in pairs.items() if ro == name) != count:
        raise ValueError('Unexpected model count')
    t(x, 6, name.capitalize(), 7.3, True, color, 'center')
    t(x+1.6, 16, f'{count} entries', 6.55, False, slate, 'center')

def position(ratio):
    return 59 + 78 * ratio

def point(x, y, is_fixed):
    if is_fixed:
        ax.plot(x, y, 's', ms=6, mfc='white', mec=fixed, mew=1.0, zorder=4)
    else:
        ax.plot(x, y, 'o', ms=3.4, mfc=expanded, mec=expanded, mew=0.35, zorder=5)

point(154, 16, True)
point(199, 16, False)
ln(0, 22, 240, 22, ink, .75)
for j, label in enumerate(('Field', 'Dst', 'Speed', 'Kp', 'Flares', 'Flux', 'Kp fusion')):
    key, y = f'D{j+1}', 28.2 + 11.75*j
    a, b = (pairs[key, ro][0] for ro in ('fixed', 'expanded'))
    crosses = min(a,b) < 1 <= max(a,b)
    if crosses:
        box(0, y-5.8, 240, 11.6, '#e2f3ef')
    t(1, y, key, 7.5, True)
    t(14, y, label, 7.35, crosses)
    ln(position(0), y, position(1.12), y, '#d6e2ea', .75)
    ln(position(a), y, position(b), y, '#8499a8', 1.4)
    point(position(a), y, True)
    point(position(b), y, False)
    for x, value, is_fixed in ((174, a, True), (218, b, False)):
        t(x, y, f'{value:.2f}', 7.75, crosses,
          fixed if is_fixed else expanded, 'center')
for x in [0, .5, 1]:
    ln(position(x), 22.6, position(x), 105, ink if x==1 else rule,
       .85 if x==1 else .55, (0,(2,1.6)) if x==1 else '-')
    t(position(x), 111, f'{x:g}', 7.2, x==1, ink, 'center')
save('resolution')

start(504,192)
with (Path(__file__).resolve().parents[1]/'history/data/interaction.csv').open() as f:
 rows=[r for r in csv.DictReader(f) if r['span']=='28']
assert len(rows)==13
for x,s,a in [(1,'Added input','left'),(99,'Panel','left'),(145,'Unit','left'),(234,'Ridge','right'),(278,'Tree','right'),(335,'Ridge > tree','center'),(380,'0','center'),(425,'Tree > ridge','center'),(502,'Diff.','right')]:
 t(x,8,s,7.85,True,ink,a)
ln(0,17,504,17,ink,.9)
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
  t(1,y,r['task'],7.9,True);t(20,y,labels[k],7.9,True);t(145,y,units[k],7.7,False,slate)
 t(99,y,panels[i],7.9)
 factor=1000 if r['metric']=='Brier' else 1
 a,b,g,l,h=[float(r[m])*factor for m in ('ridge','tree','gain','lo','hi')]
 p=float(r['adjusted']);strong=p<.05
 for x,v in [(234,a),(278,b)]:t(x,y,fmt(v),7.9,False,ink,'right')
 mid=380; scale=55/[.25,1,8,14,4,3,2][k]
 ln(mid,y-6.55,mid,y+6.55,'#7b96ab',.85)
 if first:
  span=['0.25','1','8','14','4','3','2'][k]
  t(321,y,'−'+span,7.4,False,slate,'right');t(439,y,'+'+span,7.4,False,slate,'left')
 ln(mid-55,y,mid+55,y,'#d4dfe6',.6)
 c=(teal if g>0 else rust) if strong else slate
 ln(mid+l*scale,y,mid+h*scale,y,c,1.45)
 for v in [l,h]:ln(mid+v*scale,y-1.85,mid+v*scale,y+1.85,c,.8)
 ax.plot(mid+g*scale,y,marker='D' if strong else 'o',ms=4.4,mec=c,mew=.9,mfc=c if strong else 'white')
 t(502,y,fmt(g),8,strong,c,'right')
ln(0,189,504,189,ink,.9)
save('information')
