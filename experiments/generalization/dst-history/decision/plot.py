"""Plot only the public quarterly decision results. No OMNI files required."""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np

INK, LABEL, GRAY = "#142F45", "#36536C", "#DCE5EC"
TEAL, RED = "#06766B", "#B0461B"


def figure(folder, output):
    with (folder/"quarterly.csv").open(encoding="utf8", newline="") as f:
        data = list(csv.DictReader(f))
    with (folder/"summary.csv").open(encoding="utf8", newline="") as f:
        summary = list(csv.DictReader(f))
    if len(data) != 92 or len(summary) != 3:
        raise ValueError("Expected all three chronological replays")
    plt.rcParams.update({"font.family":"DejaVu Sans", "font.size":10,
                         "text.color":INK, "axes.labelcolor":LABEL, "pdf.fonttype":42,
                         "xtick.color":LABEL, "ytick.color":LABEL, "axes.linewidth":.7})
    fig = plt.figure(figsize=(11.2,3.82), facecolor="white")
    grid = fig.add_gridspec(2,3,width_ratios=[36,48,8],height_ratios=[1,2.1],
                           left=.083,right=.98,top=.825,bottom=.234,hspace=.21,wspace=.115)
    titles = ("1976–84", "1998–2009", "2024–25")
    counts = (36,48,8)
    for col, meta in enumerate(summary):
        rows = [v for v in data if v["era"] == meta["era"]]
        n = len(rows)
        if n != counts[col]:
            raise ValueError("Wrong number of quarters")
        x = np.arange(n)
        gap = np.array([float(r["service_rmse"])-float(r["common_rmse"]) for r in rows])
        lost = np.array([100*(1-int(r["paired"])/int(r["n"])) for r in rows])
        changed = np.array([r["service"] != r["common"] for r in rows])
        if int(changed.sum()) != int(meta["disagreements"]):
            raise ValueError("Different choice counts")
        top = fig.add_subplot(grid[0,col])
        low = fig.add_subplot(grid[1,col])
        for ax in (top, low):
            ax.set_xlim(-.6,n-.4)
            ax.set_axisbelow(True)
            ax.tick_params(axis="both", length=0, labelsize=9, pad=3.5)
            for spine in ax.spines.values():
                spine.set_visible(False)
            ax.grid(axis="y",color="#D2DFE7",lw=.6)
        top.set_ylim(-3,103)
        top.set_yticks([0,50,100],["0","50","100"] if not col else [""]*3)
        top.set_xticks([])
        top.bar(x,lost,color="#3970A0",width=.83)
        top.text(0,1.43,titles[col],fontsize=11.5,weight="bold",transform=top.transAxes)
        top.text(0,1.12,("%.1f%%"%(100*int(meta["incomplete"])/int(meta["n"])))+
                 (" incomplete inputs" if col != 2 else " missing"),color=LABEL,
                 fontsize=9.5,transform=top.transAxes)
        low.set_ylim(-6.4,2.15)
        low.set_yticks([-6,-4,-2,0,2],["−6","−4","−2","0","+2"] if not col else [""]*5)
        low.axhline(0,color=LABEL,lw=.8)
        for mask,color in [(gap<0,TEAL),(gap>0,RED)]:
            low.vlines(x[mask],0,gap[mask],color=color,lw=1.7)
            low.scatter(x[mask], gap[mask], s=19,color=color,zorder=3)
        low.scatter(x[~changed],gap[~changed],s=14,marker="s",color="#BBCEDC",
                    edgecolor=LABEL,lw=.5,zorder=4)
        step = 8 if col<2 else 4
        low.set_xticks(list(range(0,n,step)), [r["year"] for r in rows[::step]])
        if not col:
            top.set_ylabel("Gaps (%)")
            low.set_ylabel("ΔRMSE (nT)")
        low.text(.5,-.315,f'{int(changed.sum())}/{n} changed',ha="center",
                 size=9.3, color=LABEL, transform=low.transAxes)
    fig.legend(handles=[Patch(color=TEAL,label="Service selection wins"),
                        Patch(color=RED,label="Common-date selection wins"),
                        Patch(facecolor="#BBCEDC",edgecolor=LABEL,label="Same choice")],
               loc="lower center",ncol=3,frameon=False,handlelength=1.25,columnspacing=3)
    output.mkdir(exist_ok=True,parents=True)
    fig.savefig(output/"decisions.pdf",metadata={"CreationDate":None,"ModDate":None})
    fig.savefig(output/"decisions.png",dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    figure(args.results,args.out)
