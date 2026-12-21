"""Vector figure of the conditional calendar bounds. Matplotlib 3.9.4."""
from pathlib import Path
import csv
import json
import argparse
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

def render(study,out):
    with (study/"curve.csv").open(encoding="utf-8",newline="") as f:
        rows=list(csv.DictReader(f))
    roots=json.loads((study/"crossings.json").read_bytes())
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":8.2,"axes.spines.top":False,
                         "axes.spines.right":False,"axes.spines.left":False,"axes.spines.bottom":False,
                         "pdf.fonttype":42,"savefig.dpi":300,"xtick.major.size":0,"ytick.major.size":0})
    ink="#193348"
    blue="#08777D"
    fill="#C6E4E1"
    orange="#AF4615"
    fig,axes=plt.subplots(1,2,figsize=(7,2.67))
    fig.subplots_adjust(left=.086,right=.982,bottom=.253,top=.696,wspace=.285)
    fig.text(.016,.94,"Relaxed minus strict AR    /    MSE difference (km/s)²",color=ink,size=9.5,weight="bold")
    handles=[Patch(facecolor=fill,edgecolor=blue,label="Full calendar: conditional range"),
             Line2D([0],[0],lw=1.8,ls="--",color=orange,label="Measured days"),
             Line2D([0],[0],lw=1,ls=":",color=ink,label="Rank boundary")]
    fig.legend(handles=handles,loc="upper left",bbox_to_anchor=(.008,.919),frameon=False,ncol=3,columnspacing=1.8,handletextpad=.5)
    for ax,key,title in zip(axes,["solo","psp"],["(a)  Solar Orbiter","(b)  Parker Solar Probe"]):
        panel=[r for r in rows if r["target"]==key]
        x,l,u,m=[[float(r[n]) for r in panel] for n in ("alpha","lower","upper","observed_mse")]
        ax.fill_between(x,l,u,color=fill,linewidth=0,zorder=2)
        for y in (l,u):
            ax.plot(x,y,color=blue,lw=1.05,zorder=3)
        ax.axhline(0,color=ink,lw=.8,zorder=3)
        ax.plot(x,m,ls="--",lw=1.55,c=orange,zorder=4)
        ax.set_xlim(0,1)
        ax.set_title(title,loc="left",color=ink,size=8.8,weight="bold",pad=5.5)
        ax.tick_params(colors=ink,pad=4)
        ax.set_axisbelow(True)
        ax.grid(axis="y",lw=.5,color="#E2E7E9")
        ax.yaxis.set_major_formatter(FuncFormatter(lambda y,pos:f"{y:,.0f}".replace("-","−")))
        if key=="solo":
            a,b=roots[key]["upper"][0],roots[key]["lower"][0]
            for t in (a,b):
                ax.axvline(t,color=ink,lw=1,ls=":",zorder=3)
            ax.set_xticks([0,a,b,.75,1],["0",f"{a:.3f}",f"{b:.3f}","0.75","1"])
            ax.set_ylim(-248,208)
            ax.set_yticks([-200,-100,0,100,200])
        else:
            ax.set_xticks([0,.25,.5,.75,1],["0","0.25","0.5","0.75","1"])
            ax.set_ylim(-3450,3480)
            ax.set_yticks([-3000,-1500,0,1500,3000])
    fig.text(.528,.073,"Weight on the last speed in the fallback    (0 = 400 km/s,  1 = last speed)",color=ink,size=8.3,ha="center")
    out.parent.mkdir(exist_ok=True,parents=True)
    fig.savefig(out.with_suffix(".pdf"),metadata={"CreationDate":None,"ModDate":None})
    fig.savefig(out.with_suffix(".png"))
    plt.close(fig)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--study",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True,help="Output stem")
    args=p.parse_args()
    render(args.study,args.out)
