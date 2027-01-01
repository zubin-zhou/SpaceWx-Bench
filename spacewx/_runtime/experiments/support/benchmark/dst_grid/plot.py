"""Optional illustration of the calendar contrast from study.json (matplotlib 3.9)."""
from pathlib import Path
import argparse
import json
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt


def render(study, out):
    reports=json.loads(study.read_bytes())
    grid=reports["grid"]["native_tree_vs_strict_tree"]["strata"]
    hour=reports["hourly"]["native_tree_vs_strict_tree"]["strata"]
    blue,teal,grey,orange="#18374f","#05776e","#4f6473","#be5628"
    mpl.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"text.color":blue,
                         "xtick.color":grey,"ytick.color":blue,"axes.unicode_minus":True})
    fig=plt.figure(figsize=(11,4.72),facecolor="white",dpi=160)
    fig.text(.035,.897,"What changes when missing inputs no longer remove forecast times?",weight="bold",size=16)
    fig.text(.035,.824,"D2   /   Dst at +24 h     ·     2023–2025 issue folds     ·     Same fitted tree on both sides",color=grey,size=11)
    fig.text(.035,.715,"Coverage of the three-hour grid",size=12,weight="bold")
    fig.text(.48,.715,"Change in policy RMSE (nT)",size=12,weight="bold")
    ax=fig.add_axes([.035,.223,.347,.423])
    for y,(name,scope) in enumerate([("All issues","calendar"),("Dst ≤ −100 nT","dst_le_minus_100"),
                                     ("Dst ≤ −200 nT","dst_le_minus_200")]):
        row=grid[scope]
        n=row["eligible"]
        strict=row["b"]["issued"]
        ax.barh(y,1,height=.24,color=orange)
        ax.barh(y,strict/n,height=.24,color=blue)
        ax.text(0,y-.21,name,va="bottom",size=10.2)
        ax.text(1,y-.21,f"{strict:,} / {n:,} kept",va="bottom",ha="right",color=grey,size=10.2)
    ax.set(xlim=(0,1),ylim=(2.38,-.73))
    ax.axis("off")
    fig.text(.035,.175,"■  Original roster",color=blue,weight="bold")
    fig.text(.202,.175,"■  Recovered issues",color=orange,weight="bold")
    b=fig.add_axes([.639,.29,.305,.361])
    b.axvline(0,color="#8fa5b5",lw=1.2)
    for i,(caption,item) in enumerate([("Original 8,055",grid["legacy"]),("All 8,760",grid["calendar"]),
                                       ("Excl. May storm",grid["without_may2024"]),("Hourly sensitivity",hour["calendar"])]):
        result=item["policy"]
        x=result["delta_nt"]
        l,r=result["interval"]["delta_ci95_nt"]
        c=teal if i else grey
        b.plot([l,r],[i,i],lw=2.6,color=c)
        b.plot(x,i,"o",color=c,ms=7)
        b.text(-.055,i,caption,transform=b.get_yaxis_transform(),ha="right",va="center",size=10.5)
        b.text(1.05,i,f"{x:+.2f}" if x else "0.00",transform=b.get_yaxis_transform(),ha="right",
               va="center",color=c,weight="bold",size=10)
    b.set(xlim=(-1.24,.37),ylim=(3.55,-.55),yticks=[],xticks=[-1.2,-.8,-.4,0])
    b.tick_params(axis="x",length=0,pad=6)
    for s in b.spines.values(): s.set_visible(False)
    fig.text(.48,.175,"Negative values favor native handling of missing inputs.",color=teal,weight="bold")
    fig.text(.035,.093,"Contrast = native tree minus strict tree with persistence at unissued times. Lines show paired 95% calendar-block intervals.",color=grey,size=9.4)
    fig.text(.035,.045,"All eight added hours at Dst ≤ −200 nT came from the May 2024 storm. The hourly replay overlaps the grid.",color=grey,size=9.4)
    fig.savefig(out)
    plt.close(fig)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    if args.out.exists(): parser.error("Choose a new file")
    render(args.study,args.out)
