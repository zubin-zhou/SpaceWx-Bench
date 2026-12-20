from pathlib import Path as P
import csv,shutil,json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
plt.rcParams.update({'font.size':8,'pdf.fonttype':42,'font.family':'DejaVu Sans','axes.linewidth':.5})
ink='#162f46';teal='#00776b';pale='#d8e5eb';grey='#546b7d';copper='#a84414';mist='#edf2f4'
def draw(w,h):
 global fig,a
 fig=plt.figure(figsize=(w,h),facecolor='white')
 a=fig.add_axes([0,0,1,1]);a.set(xlim=(0,100),ylim=(0,100));a.set_axis_off()
def label(x,y,t,c=ink,sz=8,b=False,ha='left'):
 a.text(x,y,t,color=c,fontsize=sz,va='center',ha=ha,fontweight='bold' if b else 'normal')
def box(x,y,w,h,c):
 a.add_patch(Rectangle((x,y),w,h,facecolor=c,edgecolor='none'))
def end(name):
 fig.savefig(out/(name+'.pdf'),metadata={'CreationDate':None,'ModDate':None})
 plt.close(fig)
out=P(__file__).parent
rows=list(csv.DictReader((out/'storms.csv').open()))
draw(3.37,1.03)
for x,t,c in [(0,'First hit per event',teal),(60,'Repeat hits',grey)]:
 box(x,86,3.5,10,c if x==0 else pale);label(x+5,91,t,c,7.4,True)
for i,(m,txt) in enumerate([('bulletin','Bulletin'),('history','History')]):
 y=59-i*35
 s=[int(r['timely_bins'])for r in rows if r['model']==m]
 h=sum(k>0 for k in s);n=sum(s)
 label(0,y,txt,ink,8,True)
 start=24
 split=start+75*h/n
 box(start,y-13,split-start,26,teal);box(split,y-13,99-split,26,pale)
 label((start+split)/2,y,str(h)+' events','white',8,True,'center')
 label((split+99)/2,y,str(n-h)+' repeats',ink,8,True,'center')
end('coverage')
draw(7,1.19)
panels = [
 ('1  Fix the calendar', 'Measurements', 'Bulletin editions', 'Deadline and target'),
 ('2  Compare forecasts', 'D1–D3   Sensor histories', 'D4–D5   Outlook updates', 'D6–D7   Combined inputs'),
 ('3  Replay decisions', 'D7 → R1   Storms', 'D5 → R2   Flare days', 'D6 → R3   Radio flux'),
 ('4  Test a ranking', 'Lose the same files', 'Use surviving editions', 'Bound the score gap')]
for j,(head,*body) in enumerate(panels):
 x=[0,24,51.4,76][j]
 width=[21.7,25.1,22.3,24][j]
 col=teal if j>=2 else ink
 box(x,76,width,24,col)
 label(x+1.05,88,head,'white',8,True)
 box(x,20,width,55,mist if j<2 else '#e6f2ef')
 for jj,line in enumerate(body):
  label(x+1.05,65-jj*17.7,line,ink,7.75)
 if j<3:label(x+width+1.15,48,'›',teal,13,True,'center')
label(0,8,'30 Oct 2025',ink,7.8,True)
label(13.3,8,'Two deadlines',grey,7.8)
label(25.8,8,'→',teal,8.1,True)
label(29.5,8,'Two active intervals',ink,7.8)
label(46.4,8,'→',teal,8.1,True)
label(50,8,'One event',ink,7.8)
label(59.7,8,'→',teal,8.1,True)
label(63.3,8,'Does it keep a timely warning?',teal,7.9,True)
end('inputs')
draw(7,1.58)
for i,(txt,c,symbol) in enumerate([('Bulletin',ink,'o'),('History',teal,'^')]):
 x=[0,24][i]
 a.scatter([x+1],[93],s=20,c=c,marker=symbol)
 label(x+2.7,93,txt,c,8,True)
label(99.5,93,'Each column shows the notice before one event',grey,7.8,False,'right')
for yr,left,width in [('2025',7.8,54.6),('2026',65.5,34.1)]:
 data=[[r for r in rows if r['onset'][:4]==yr and r['model']==m] for m in ('bulletin','history')]
 n=len(data[0]);xs=left+(np.arange(n)+.5)*width/n
 label(left+width/2,6,yr+'   /   '+str(n)+' events',ink,7.7,True,'center')
 for val in [0,12,24,36,48]:
  y=22+val*1.23
  a.plot([left,left+width],[y,y],color=pale,lw=.7,zorder=0)
  if yr=='2025':label(left-1,y,str(val)+' h' if val else 'Miss',grey,7,False,'right')
 for x,r,s in zip(xs,*data):
  assert r['onset']==s['onset']
  v,w=[int(k['notice_h']) for k in [r,s]]
  y,z=22+v*1.23,22+w*1.23
  if v+w:
   a.plot([x,x],[y,z],lw=1.1,color=grey if min(v,w)>0 else '#8fc7c1' if w else '#b2bdca',zorder=0)
  else:a.scatter([x],[22],s=6,c='#c4ced5',marker='.',linewidth=0)
  if v:a.scatter(x-(.14 if v==w else 0),y,s=10.5,c=ink,marker='o',lw=.2,edgecolor='white')
  if w:a.scatter(x+(.17 if v==w else 0),z,s=14,c=teal,marker='^',lw=.22,edgecolor='white')
end('events')
