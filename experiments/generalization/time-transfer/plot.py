"""Draw the phase comparison and reachable loss pairs directly from the replay."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon
from matplotlib.lines import Line2D

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"benchmark"))
from joint_bounds import coefficients,identify
from data import hour,require,read
from forecast import stream

INK = "#172F44"
LABEL = "#37516A"
LINE = "#A6B6C4"
TEAL = "#08766D"
BLUE = "#1C548D"
RED = "#AC431E"


def hull(c,v):
    """Walk each generator and its opposite in polar order."""
    e = v.copy()
    e[(e[:,1]<0) | ((e[:,1]==0)&(e[:,0]<0))] *= -1
    e = e[np.argsort(np.arctan2(e[:,1],e[:,0]))]
    start = c-e.sum(axis=0)
    points = start+np.vstack([np.zeros(2),np.cumsum(np.vstack([2*e,-2*e]),axis=0)])
    np.testing.assert_allclose(points[0],points[-1],rtol=0,atol=1e-7)
    return points[:-1]


def polygon(folder,cache):
    rows = [r for r in read(folder/"pvo-issuance-local.csv") if r["issue_utc"][11:13]=="00"]
    a = np.array([[float(r["relaxed"] or r[k]) for k in ("constant","last")] for r in rows])
    b = np.array([[float(r["strict"] or r[k]) for k in ("constant","last")] for r in rows])
    observations,_ = stream(cache,"pvo")
    y = np.array([observations.get(hour(r["target_utc"]),np.nan) for r in rows])
    c,v = coefficients(a,b,y,np.ones(len(y)),(125.,1000.))
    obj = identify(c,v)
    ref = next(r for r in json.loads((folder/"joint.json").read_bytes())
               if r["panel"]=="pvo" and r["contrast"]=="control" and r["phase"]=="00")
    require(obj["feasible"]==ref["feasible"]==["AA","AB","BA"], "Unexpected sign set")
    xy = hull(c,v)
    np.testing.assert_allclose([xy.min(axis=0),xy.max(axis=0)],np.array(ref["bounds"]).T,atol=1e-7)
    q = obj["dual_weights"]["BB"]
    np.testing.assert_allclose((xy@[q,1.-q]).max(),obj["margins"]["BB"],atol=1e-7)
    return xy/1000.


def setup():
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":8.1,"axes.titlesize":8.9,
        "axes.titleweight":"bold","text.color":INK,"axes.labelcolor":INK,"axes.edgecolor":LINE,
        "axes.linewidth":.6,"axes.spines.top":False,"axes.spines.right":False,
        "xtick.color":LABEL,"ytick.color":LABEL,"xtick.labelsize":7.35,"ytick.labelsize":7.35,
        "xtick.major.size":2.5,"ytick.major.size":2.5,"xtick.major.pad":2.2,"ytick.major.pad":2.2,
        "pdf.fonttype":42,"ps.fonttype":42,"axes.unicode_minus":True})


def decorate(ax,title,lim,xticks,yticks):
    ax.set_title(title,loc="left",pad=8)
    ax.set_xlim(*lim[:2])
    ax.set_ylim(*lim[2:])
    ax.set_xticks(xticks)
    ax.set_yticks(yticks)
    ax.axhline(0,color="#445969",lw=.75,zorder=2)
    ax.axvline(0,color="#445969",lw=.75,zorder=2)
    ax.set_xlabel("400 km/s fallback",labelpad=3)
    ax.set_ylabel("Last-speed fallback",labelpad=2)


def plot(folder,cache,out):
    setup()
    fig = plt.figure(figsize=(7.04,2.79),layout=None)
    a = fig.add_axes([.066,.234,.402,.605])
    b = fig.add_axes([.574,.234,.403,.605])
    decorate(a,"a   Solar Orbiter 2026  ·  ΔRMSE (km/s)",(-7.0,3.,-6.3,3.3),
             [-6,-4,-2,0,2],[-6,-4,-2,0,2])
    rows = [r for r in read(folder/"scores.csv") if r["panel"]=="solo_later" and r["contrast"]=="control"]
    require(len(rows)==25,"Wrong number of phases")
    clock = {r["phase"]:(float(r["constant_gap"]),float(r["last_gap"])) for r in rows}
    a.axvspan(-7,0,ymin=6.3/9.6,ymax=1,facecolor="#FCEDE6",zorder=0)
    a.axvspan(0,3,ymin=0,ymax=6.3/9.6,facecolor="#FCEDE6",zorder=0)
    a.grid(True,lw=.4,color="#D9E1E7",zorder=0)
    other = [p for t,p in clock.items() if t not in ("00","pooled")]
    a.scatter(*zip(*other),s=17,facecolor="#566E86",linewidth=.35,edgecolor="white",zorder=4)
    a.scatter(*clock["00"],marker="D",s=31,facecolor=RED,edgecolor="white",lw=.5,zorder=6)
    a.scatter(*clock["pooled"],marker="P",s=56,facecolor=TEAL,edgecolor="white",lw=.6,zorder=6)
    a.annotate("00 UTC",xy=clock["00"],xytext=(-5.18,2.77),color=RED,weight="bold",size=7.2,
               arrowprops=dict(arrowstyle="-",lw=.65,color=RED,shrinkA=1,shrinkB=3),zorder=7)
    a.annotate("Pooled",xy=clock["pooled"],xytext=(-5.65,-1.49),color=TEAL,weight="bold",size=7.2,
               arrowprops=dict(arrowstyle="-",lw=.7,color=TEAL,shrinkA=1,shrinkB=4),zorder=7)
    a.text(-6.70,-5.78,"A wins twice",fontsize=7.1,color=LABEL)
    a.text(.27,2.63,"B twice",fontsize=7.1,color=LABEL)
    a.text(.25,-5.77,"B then A",fontsize=6.9,color=RED)
    a.text(-2.95,2.68,"A then B",fontsize=6.9,color=RED)
    poly = polygon(folder,cache)
    decorate(b,"b   PVO 00 UTC  ·  ΔMSE (10³ km²/s²)",(-5,4.0,-3.45,2.54),
             [-4,-2,0,2,4],[-3,-2,-1,0,1,2])
    x0,y0 = poly.min(axis=0)
    x1,y1 = poly.max(axis=0)
    b.add_patch(Rectangle((x0,y0),x1-x0,y1-y0,facecolor="#EFF3F6",edgecolor=LABEL,
                          lw=.8,linestyle=(0,(3,2)),zorder=0))
    b.add_patch(Rectangle((0,0),x1,y1,facecolor="#FCE4D7",lw=0,zorder=1))
    b.add_patch(Polygon(poly,closed=True,facecolor="#7BC7BE",edgecolor="#045A54",lw=1.05,zorder=3))
    b.text(1.77,1.15,"B twice\nimpossible",fontsize=7.3,weight="bold",ha="center",va="center",color=RED)
    b.text(-2.29,1.48,"A then B",fontsize=7.4,color=INK)
    b.text(1.18,-2.70,"B then A",fontsize=7.4,color=INK,ha="center")
    b.annotate("A twice",xy=(-.62,-.51),xytext=(-4.05,-1.86),size=7.4,color=INK,
               arrowprops=dict(arrowstyle="-",lw=.7,color=LABEL,shrinkA=1,shrinkB=1))
    a.legend(handles=[Line2D([],[],linestyle="",color="#566E86",marker="o",ms=4,label="Other UTC hours"),
                      Rectangle((0,0),1,1,fc="#FCEDE6",ec="#DCB8A8",lw=.45,label="Opposite winners")],
             loc="lower center",bbox_to_anchor=(.5,-.405),ncol=2,frameon=False,fontsize=7.0,
             borderpad=0,handletextpad=.45,columnspacing=1.15,handlelength=1.3)
    b.legend(handles=[Rectangle((0,0),1,1,fc="#EFF3F6",ec=LABEL,lw=.75,ls="--",label="Separate ranges"),
                      Rectangle((0,0),1,1,fc="#7BC7BE",ec=TEAL,lw=.7,label="Shared outcomes")],
             loc="lower center",bbox_to_anchor=(.5,-.405),ncol=2,frameon=False,fontsize=7.0,
             borderpad=0,handletextpad=.45,columnspacing=1.15,handlelength=1.4)
    out.parent.mkdir(exist_ok=True,parents=True)
    fig.savefig(out.with_suffix(".pdf"),metadata={"CreationDate":None,"ModDate":None})
    fig.savefig(out.with_suffix(".png"),dpi=240)
    plt.close(fig)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("study","cache","out"):
        parser.add_argument("--"+k,type=Path,required=True)
    args = parser.parse_args()
    plot(args.study,args.cache,args.out)
