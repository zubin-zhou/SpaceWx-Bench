"""Plot the controlled Dst delivery test using aggregate public results."""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

INK,LABEL,GRAY = "#142F45","#36536C","#DCE5EC"
TEAL,RED,BLUE = "#06766B","#B0461B","#435C99"


def figure(folder,out):
    def read(name):
        with (folder/name).open(encoding="utf8",newline="") as f:
            return list(csv.DictReader(f))
    scores = read("comparisons.csv")
    rotations = read("rotations.csv")
    if (len(scores),len(rotations)) != (300,18):
        raise ValueError("Expected all three periods and every phase")
    periods = ("early","historical","recent")
    dates = ("1976–84","1998–2009","2024–25")
    rates = (0,25,50,75)
    def series(era,key):
        values = {int(r["pct"]):float(r[key]) for r in scores if
                  r["era"]==era and r["days"]=="0"}
        return np.array([values[p] for p in rates])
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10.6,"text.color":INK,
                         "axes.labelcolor":LABEL,"pdf.fonttype":42,"xtick.color":LABEL,
                         "ytick.color":LABEL,"axes.linewidth":.7})
    fig,(left,right) = plt.subplots(1,2,figsize=(11.3,3.72),facecolor="white")
    fig.subplots_adjust(left=.057,right=.975,bottom=.21,top=.747,wspace=.18)
    colors = [BLUE,TEAL,RED]
    for ax in (left,right):
        ax.set_axisbelow(True)
        ax.set_xlim(-.3,3.34)
        ax.set_xticks(range(4),[f"{p}%" for p in rates])
        ax.grid(axis="y",color=GRAY,lw=.7)
        ax.tick_params(length=0,pad=5)
        ax.set_xlabel("Additional missed tree forecasts",labelpad=6)
        for item in ax.spines.values():
            item.set_visible(False)
    left.set_ylim(19.12,22.35)
    left.set_yticks([19.5,20,20.5,21,21.5,22])
    left.set_title("a    Next-quarter error, 1998–2009 (nT)",loc="left",weight="bold",size=11.6,pad=35)
    x = np.arange(4)
    for k,name,color,marker in (("common","Common",RED,"o"),("service","Service",TEAL,"s"),
                                ("unchanged","Original Service choices",BLUE,"^")):
        values = series("historical",k)
        left.plot(x,values,color=color,marker=marker,lw=1.8,ms=5.8,label=name,
                  ls="--" if k=="unchanged" else "-",mfc="white" if k=="unchanged" else color)
        left.text(x[-1]-.03,values[-1]+.13,f"{values[-1]:.2f}",ha="center",color=color,
                  fontsize=10,weight="bold")
    left.legend(loc="lower left",bbox_to_anchor=(0,1.016),borderaxespad=0,frameon=False,ncol=3,
                handlelength=1.65,columnspacing=1.24,handletextpad=.5,fontsize=9.6)
    right.set_ylim(-5.,1.)
    right.set_yticks([-5,-4,-3,-2,-1,0,1])
    right.axhline(0,color=INK,lw=.9)
    right.set_title("b    Service minus Common (nT)",loc="left",weight="bold",size=11.6,pad=35)
    for i,era in enumerate(periods):
        off = (i-1)*.184
        points = series(era,"gap")
        color = colors[i]
        for j,pct in enumerate(rates[1:],1):
            subset = [r for r in rotations if r["era"]==era and int(r["pct"])==pct]
            low = min(float(r["minimum"]) for r in subset)
            high = max(float(r["maximum"]) for r in subset)
            right.plot([j+off]*2,[low,high],color=color,lw=1.55)
            for val in (low,high):
                right.plot(j+off,val,marker="_",ms=6,color=color)
        right.plot(x+off,points,color=color,marker=("D","s","o")[i],ms=6.2,ls="none",
                   mec="white",mew=.6,label=dates[i])
    right.legend(loc="lower left",bbox_to_anchor=(0,1.016),borderaxespad=0,frameon=False,ncol=3,
                 handlelength=1.35,columnspacing=1.65,handletextpad=.4,fontsize=9.6)
    out.mkdir(exist_ok=True,parents=True)
    fig.savefig(out/"delivery.pdf",metadata={"CreationDate":None,"ModDate":None})
    fig.savefig(out/"delivery.png",dpi=200)
    plt.close(fig)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--results",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args = p.parse_args()
    figure(args.results,args.out)
