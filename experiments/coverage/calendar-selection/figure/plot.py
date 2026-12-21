"""Render the four tested calendars and the two D3 uncertainty comparisons."""

import argparse
import json
import math
from pathlib import Path

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def cells(total, measured, passed, both):
    """Counts for pass/observed, pass/unobserved, fail/observed, fail/unobserved."""
    counts = (both, passed - both, measured - both, total - passed - measured + both)
    require(min(counts) >= 0 and sum(counts) == total > 0, "Invalid coverage cells")
    return counts


def collect(d1, d2, d3):
    wind = json.loads(d1.read_bytes())["strata"]["calendar"]["counts"]
    dst = json.loads(d2.read_bytes())["grid"]["native_tree_vs_strict_tree"]["strata"]["calendar"]
    transfer = json.loads(d3.read_bytes())["directions"]
    panels = [
        ("D1   Wind", cells(wind["eligible"], wind["verified"], wind["complete"],
                           wind["complete_verified"])),
        ("D2   Dst", cells(dst["eligible"], dst["truth_known"], dst["b"]["issued"],
                          dst["b"]["issued_verified"])),
    ]
    require(dst["eligible"] - dst["b"]["issued"] == dst["incomplete_inputs"],
            "D2 reference must be the strict tree")
    comparisons = []
    for tag, name in (("solo", "Solar Orbiter"), ("psp", "PSP")):
        entry = transfer[tag]
        scope = entry["strata"]
        old, added, every = (scope[k] for k in ("legacy", "added", "calendar"))
        counts = cells(every["eligible"], every["verified"], old["eligible"], old["verified"])
        require(sum(counts[2:]) == added["eligible"] and counts[2] == added["verified"],
                "D3 input rules differ")
        panels.append(("D3   " + name, counts))
        contrast = entry["relaxed_minus_strict"]["calendar"]
        measured = contrast["observed"]
        ci = measured["ci95"]
        point = measured["delta_rmse"]
        bounds = contrast["all_truth_delta_mse_bounds"]
        require(contrast["verified"] == every["verified"] and contrast["eligible"] == every["eligible"],
                "D3 scoring scopes differ")
        require(math.isclose(measured["a_rmse"] - measured["b_rmse"], point, abs_tol=1e-10),
                "D3 policy difference changed")
        require(-3.45 <= ci[0] <= point <= ci[1] <= .55 and -3450 <= bounds[0] <= bounds[1] <= 3450,
                "Recheck the plot range for this release")
        comparisons.append((name, ci, point, bounds))
    return panels, comparisons


def signed(x, dec):
    return f"{x:+,.{dec}f}".replace("-", "−")


def render(panels, comparisons, out):
    mpl.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42, "ps.fonttype": 42,
                         "hatch.linewidth": .52, "pdf.use14corefonts": False})
    w, h = 504, 165.6
    fig = plt.figure(figsize=(w/72, h/72), dpi=120, facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, w), ylim=(h, 0))
    ax.set_axis_off()
    ink, muted, rule = "#152d42", "#42576b", "#b8c6d1"
    blue, orange = "#19587c", "#c25415"
    styles = [(blue, blue, None), ("#d5e7f2", blue, "////"),
              (orange, orange, None), ("#fce3cb", orange, "////")]
    labels = []

    def text(x, y, value, size=8.2, align="left", color=ink, bold=False):
        labels.append(ax.text(x, y, value, fontsize=size, ha=align, va="center", color=color,
                              fontweight="bold" if bold else "normal"))

    def line(x1, y1, x2, y2, color=rule, width=.55):
        ax.plot([x1, x2], [y1, y2], color=color, lw=width, solid_capstyle="butt", zorder=1)

    def box(x, y, width, height, style):
        face, edge, hatch = styles[style]
        ax.add_patch(Rectangle((x, y-height/2), width, height, facecolor=face, edgecolor=edge,
                               lw=0, hatch=hatch))

    text(2, 8, "(a)  Input eligibility and verification", size=9.7, bold=True)
    text(253, 8, "(b)  D3 relaxed minus strict AR", size=9.7, bold=True)
    line(2, 17, 238, 17)
    line(253, 17, 502, 17)
    line(245.5, 2, 245.5, 162)

    xlo, xhi = 81, 207
    for name, x in (("Target", 2), ("Share of scheduled issues", xlo)):
        text(x, 27, name, color=muted)
    text(238, 27, "Total", align="right", color=muted)
    for i, (name, counts) in enumerate(panels):
        y, total = 43 + 19*i, sum(counts)
        text(2, y, name)
        text(238, y, f"{total:,}", align="right")
        start = xlo
        for j, n in enumerate(counts):
            width = (xhi-xlo)*n/total
            if width:
                box(start, y, width, 12, j)
                start += width
    for p in (0, 50, 100):
        x = xlo + (xhi-xlo)*p/100
        line(x, 109, x, 112, muted, .65)
        text(x, 118, f"{p}%", 8.1, "center", muted)
    for j, label in enumerate(("Pass, measured", "Pass, missing target",
                               "Fail, measured", "Fail, missing target")):
        x, y = 3 + (j%2)*116, 136 + (j//2)*16
        box(x, y, 13, 9, j)
        text(x+18, y, label, 8.1)

    lo, hi = 312, 423
    for section, (sub, limits, ticks) in enumerate([
        ("Measured targets    ΔRMSE (km/s), 95% orbit CI", (-3.45, .55), (-3, -2, -1, 0)),
        ("All targets    ΔMSE (km/s)², conditional bounds", (-3450, 3450), (-3000, 0, 3000)),
    ]):
        t = 27 + 71*section
        text(253, t, sub, 8.3, color=muted, bold=True)

        def at(v):
            return lo + (hi-lo)*(v-limits[0])/(limits[1]-limits[0])

        for tick in ticks:
            x = at(tick)
            line(x, t+10, x, t+43, muted if tick==0 else "#d2dbe2", .9 if tick==0 else .45)
            text(x, t+51, f"{tick:,}".replace("-", "−"), 8.1, "center", muted)
        for row, (name, ci, estimate, bounds) in enumerate(comparisons):
            y = t+18+17*row
            text(253, y, name, 8.1)
            low, high = ci if not section else bounds
            a, b = at(low), at(high)
            if not section:
                line(a, y, b, y, blue, 1.7)
                for x in (a, b):
                    line(x, y-2.4, x, y+2.4, blue, 1)
                ax.plot(at(estimate), y, marker="o", markersize=4.8, color=blue, zorder=2)
            else:
                line(a, y, b, y, orange, 5)
            decimals = 2 if not section else 0
            text(502, y, f"[{signed(low,decimals)}, {signed(high,decimals)}]",
                 8.1, "right", ink)
    line(253, 87, 502, 87)

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    bboxes = [txt.get_window_extent(renderer) for txt in labels]
    for idx, b in enumerate(bboxes):
        require(fig.bbox.contains(b.x0,b.y0) and fig.bbox.contains(b.x1,b.y1),
                f"Clipped text {labels[idx].get_text()}")
        for prev, other in enumerate(bboxes[:idx]):
            require(not b.overlaps(other), f"Overlap {labels[idx].get_text()} / {labels[prev].get_text()}")
    out.parent.mkdir(exist_ok=True, parents=True)
    fig.savefig(out.with_suffix(".pdf"), metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(out.with_suffix(".png"), dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for option in ("d1", "d2", "d3", "out"):
        cli.add_argument("--"+option, type=Path, required=True)
    args = cli.parse_args()
    render(*collect(args.d1, args.d2, args.d3), args.out)
