from pathlib import Path
import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from collections import defaultdict
root=Path(__file__).resolve().parent
d=defaultdict(lambda:defaultdict(lambda:[0,0]))
for r in csv.DictReader((root/'grid.csv').open()):
 p=d[r['model']][int(r['cap'])]
 for i,v in enumerate(['F','H']): p[i]+=int(r[v])
plt.rcParams.update({'font.size':7.4,'pdf.fonttype':42,'text.color':'#18304b','axes.labelcolor':'#18304b','axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.edgecolor':'#adc0d0'})
fig,axes=plt.subplots(1,4,figsize=(7,1.66))
fig.subplots_adjust(left=.054,bottom=.265,top=.72,right=.979,wspace=.17)
style=[('#193954',(0,(3,1.5)),'s'),('#007d70','-','o')]
for j,(ax,k,name) in enumerate(zip(axes,['','LightGBM','TCN','Patch'],['Ridge','LightGBM','Temporal CNN','Patch Transformer'])):
 ax.set_title(name,fontsize=8.2,fontweight='bold',pad=3)
 ax.set_xlim(0,2500);ax.set_ylim(0,54)
 ax.set_xticks([0,1200,2400]);ax.set_yticks([0,20,40])
 ax.tick_params(length=0,pad=2,colors='#415974',labelleft=not j)
 ax.axvline(1089,color='#8498a8',lw=.68,ls=(0,(2,2)),zorder=0)
 ax.set_axisbelow(True);ax.grid(axis='y',color='#d4e1e7',lw=.55)
 for m,(col,ls,mk) in zip('BR',style):
  z=d[k+m]; assert sorted(z)==list(range(25,256))
  ax.plot(*zip(*(z[n] for n in sorted(z))),color=col,lw=1.15,ls=ls)
  x,y=z[127]
  ax.plot(x,y,color=col,mec='white',mew=.65,ms=5.6,marker=mk,zorder=5)
  side=1 if (m=='B')==(j>0) else -1
  ax.annotate(str(y),(x,y),xytext=(-7*side if j==1 else -5*side,5 if side==1 else -10),textcoords='offset points',ha='right' if side==1 else 'left',color=col,fontsize=7.7,weight='bold',bbox=dict(boxstyle='square,pad=0.06',facecolor='white',edgecolor='none'))
fig.text(.01,.933,'Storms covered',fontsize=8,weight='bold')
fig.text(.51,.04,'False alarm hours on test dates',ha='center',fontsize=8)
fig.legend([Line2D([],[],color=c,ls=l,marker=m,ms=4,lw=1.2) for c,l,m in style],['Bulletin','History'],ncol=2,loc='upper center',bbox_to_anchor=(.47,1.02),frameon=False,fontsize=8,borderpad=0)
fig.text(.99,.933,'Markers at 5% validation allowance',ha='right',fontsize=7.7)
fig.savefig(root/'events.pdf',metadata={'CreationDate':None})


