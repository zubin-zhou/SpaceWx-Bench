"""Plot the two review objectives from the published aggregates, without any raw data."""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

INK, LABEL, GRAY = "#142F45", "#36536C", "#DFE7ED"
TEAL, RED, BLUE = "#06766B", "#B0461B", "#4E6990"
PALE = "#A7BCC9"


def figure(folder, output):
    with (folder/"summary.csv").open(encoding="utf8",newline="") as f:
        data = list(csv.DictReader(f))
    rows = {(x["panel"],x["method"]):x for x in data if x["days"]=="all" and
            x["phase_set"]=="midnight" and x["loss"]=="mse"}
    if len(data)!=420 or len(rows)!=35 or rows["all","width"]["windows"]!="3308":
        raise ValueError("Expected the complete D3 review analysis")
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10.4,
                         "text.color":INK,"axes.labelcolor":LABEL,"pdf.fonttype":42,
                         "xtick.color":LABEL,"ytick.color":LABEL,"axes.linewidth":.7})
    fig,axes = plt.subplots(1,3,figsize=(11.6,3.27),facecolor="white",
                            gridspec_kw=dict(width_ratios=(1.95,2,3)))
    fig.subplots_adjust(left=.15,right=.987,top=.795,bottom=.245,wspace=.15)
    rules = ("width","constant","last","variance","unweighted","informative","uniform")
    names = ("Both policies","400 only","Last only","Variance","No orbit weights",
             "Random if different","Random over all")
    colors = dict(width=TEAL,constant=RED,informative=BLUE)
    def style(ax):
        ax.set_axisbelow(True)
        ax.tick_params(length=0,pad=5)
        for obj in ax.spines.values():
            obj.set_visible(False)
    for j,title in enumerate(("Width removed (%)","Newly certified")):
        ax = axes[j]
        style(ax)
        ax.grid(axis="x",color=GRAY,lw=.7)
        ax.set_ylim(-.52,6.52)
        ax.set_yticks(range(7),names[::-1] if j==0 else [""]*7)
        for i,rule in enumerate(rules):
            value = float(rows["all",rule]["gained" if j else "removed_fraction"])
            if not j:
                value *= 100
            color = colors.get(rule,PALE)
            ax.barh(6-i,value,height=.57,color=color)
            label = f"{value:.3f}" if not j else (f"{value:.1f}" if i>=5 else str(int(value)))
            ax.text(value+(4.2 if j else .54),6-i,label,va="center",size=10,
                    color=INK if color==PALE else color)
        ax.set_xlim(0,235 if j else 30)
        ax.set_xticks([0,100,200] if j else [0,10,20])
        ax.set_title(("a   ","b   ")[j]+title,loc="left",size=11.1,weight="bold",pad=12)
    ax = axes[2]
    style(ax)
    ax.grid(axis="y",color=GRAY,lw=.7)
    ax.set_title("c   New certificates by panel",loc="left",size=11.1,weight="bold",pad=12)
    panels = ("solo","psp","solo_later","pvo")
    for j,key in enumerate(panels):
        for i,rule in enumerate(colors):
            val = float(rows[key,rule]["gained"])
            ax.bar(j+(i-1)*.224,val,color=colors[rule],width=.205)
        val = int(rows[key,"width"]["can_gain"])
        ax.plot([j-.345,j+.345],[val]*2,color=INK,lw=1.5,solid_capstyle="butt")
        ax.text(j,val+2,str(val),size=9.4,ha="center")
    ax.set_xticks(range(4),["SolO","PSP","SolO 2026","PVO"],size=9.3)
    ax.set_xlim(-.58,3.58)
    ax.set_ylim(0,134)
    ax.set_yticks([0,50,100])
    fig.legend(handles=[Patch(color=TEAL,label="Both policies"),Patch(color=RED,label="400 only"),
                        Patch(color=BLUE,label="Random if different"),
                        plt.Line2D([0,1],[0,0],color=INK,lw=1.5,label="Hindsight limit")],
               loc="lower center",frameon=False,ncol=4,columnspacing=2.9,handlelength=1.25)
    output.mkdir(exist_ok=True,parents=True)
    fig.savefig(output/"review.pdf",metadata={"CreationDate":None,"ModDate":None})
    fig.savefig(output/"review.png",dpi=200)
    plt.close(fig)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    figure(args.results,args.out)
