"""Generate the Dst backup comparison using only summary.csv and quarterly.csv."""

import argparse
import csv
from math import sqrt
from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

INK = "#132F45"
TEXT = "#324E64"
LINE = "#C7D6DF"
COLORS = {"P": "#B44512", "N": "#05736D"}
SHAPE = {"P": "o", "N": "D"}
ERAS = (("early", "1976–84"), ("historical", "1998–2009"), ("recent", "2024–25"))


def read(path):
    with path.open(newline="", encoding="utf8") as fp:
        return list(csv.DictReader(fp))


def panel(data, era, b):
    rows = [x for x in data if x["era"] == era and x["plan"] == b]
    return rows


def make(src, out):
    rows = read(src / "summary.csv")
    quarters = read(src / "quarterly.csv")
    if len(rows) != 12 or len(quarters) != 368:
        raise ValueError("Use the complete backup study")
    data = {}
    for era, _ in ERAS:
        for b in ("P", "N"):
            (r,) = panel(rows, era, b)
            pieces = panel(quarters, era, b)
            for rule in ("tree", "ridge", "service", "common"):
                score = sqrt(
                    sum(float(x[rule + "_sse"]) for x in pieces) / sum(int(x["n"]) for x in pieces)
                )
                if abs(score - float(r[rule])) > 1.0e-9:
                    raise ValueError(rule)
            if int(r["disagreements"]) != sum(x["common"] != x["service"] for x in pieces):
                raise ValueError("Disagreements")
            if int(r["service_wins"]) != sum(float(x["delta_mse"]) < -1.0e-9 for x in pieces):
                raise ValueError("Wins")
            data[era, b] = r
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 11.8,
            "pdf.fonttype": 42,
            "text.color": INK,
            "axes.labelcolor": TEXT,
            "xtick.color": TEXT,
            "ytick.color": TEXT,
            "axes.unicode_minus": True,
        }
    )
    fig = plt.figure(figsize=(11.2, 3.64), facecolor="white")
    left = fig.add_axes([0.125, 0.245, 0.293, 0.532])
    right = fig.add_axes([0.680, 0.245, 0.241, 0.532])
    for ax in (left, right):
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.set_axisbelow(True)
        ax.tick_params(axis="both", length=0, labelsize=10.6, pad=4)
        ax.grid(axis="x", color="#DCE7EC", lw=0.8)
        ax.tick_params(axis="x", bottom=False)
    for xpos, title in (
        (0.006, "a   Test RMSE in 1976–84 (nT)"),
        (0.436, "b   Service minus Common RMSE (nT)"),
    ):
        fig.text(xpos, 0.945, title, fontsize=13.3, color=INK, weight="bold", va="top")
    left.set_xlim(20.08, 24.83)
    left.set_xticks([21, 22, 23, 24])
    left.set_ylim(3.52, -0.53)
    left.set_yticks([0, 1, 2, 3], ["Common", "Service", "Fixed tree", "Fixed Ridge"])
    left.tick_params(axis="y", labelsize=11.6, pad=14)
    left.text(
        0,
        1.12,
        "Lower error is better",
        ha="left",
        va="center",
        size=10.7,
        transform=left.transAxes,
        color=TEXT,
    )
    for j, k in enumerate(("common", "service", "tree", "ridge")):
        x, y = [float(data["early", b][k]) for b in ("P", "N")]
        left.plot([x, y], [j, j], color="#9EAFBC", lw=2.4, zorder=1)
        if k == "ridge":
            left.scatter(x, j, s=47, c=INK, marker="s", zorder=4)
            left.annotate(
                f"{x:.3f}",
                (x, j),
                xytext=(8, 0),
                textcoords="offset points",
                color=INK,
                va="center",
                ha="left",
                size=10.4,
            )
            continue
        for b, v, shift, side in [("P", x, 8, "left"), ("N", y, -8, "right")]:
            left.scatter(
                v, j, marker=SHAPE[b], s=58, color=COLORS[b], zorder=3, ec="white", linewidth=0.75
            )
            left.annotate(
                f"{v:.3f}",
                (v, j),
                xytext=(shift, 0),
                textcoords="offset points",
                color=COLORS[b],
                va="center",
                ha=side,
                size=10.4,
                weight="medium",
            )
    right.set_xlim(-3.24, 0.52)
    right.set_xticks([-3, -2, -1, 0])
    right.set_yticks([])
    right.set_ylim(6.08, -0.52)
    right.axvline(0, color=TEXT, lw=1.05)
    right.axhspan(1.68, 3.97, color="#EFF4F7", zorder=-2)
    for x, t in [
        (-0.87, "Period"),
        (-0.503, "Changed"),
        (-0.194, "Won"),
        (0.5, "Gap and 95% interval"),
        (1.14, "Gap"),
    ]:
        right.text(
            x, 1.12, t, color=TEXT, size=10.5, transform=right.transAxes, ha="center", va="center"
        )
    for j, (era, label) in enumerate(ERAS):
        right.text(
            -0.87,
            j * 2.3 + 0.5,
            label,
            transform=right.get_yaxis_transform(),
            size=11.1,
            ha="center",
            va="center",
            color=INK,
        )
        for i, b in enumerate(("P", "N")):
            y = 2.3 * j + i
            r = data[era, b]
            d = float(r["gap"])
            if r["gap1_lo"]:
                lo, hi = [float(r[k]) for k in ("gap1_lo", "gap1_hi")]
                right.hlines(y, lo, hi, lw=2.0, color=COLORS[b], zorder=2)
                right.vlines([lo, hi], y - 0.133, y + 0.133, color=COLORS[b], lw=1.3, zorder=2)
            right.scatter(
                d, y, s=53, color=COLORS[b], marker=SHAPE[b], edgecolor="white", lw=0.55, zorder=4
            )
            right.text(
                -0.503,
                y,
                r["disagreements"] + "/" + r["quarters"],
                ha="center",
                va="center",
                color=COLORS[b],
                transform=right.get_yaxis_transform(),
                size=10.8,
            )
            right.text(
                -0.194,
                y,
                r["service_wins"] if int(r["disagreements"]) else "–",
                ha="center",
                va="center",
                color=COLORS[b],
                transform=right.get_yaxis_transform(),
                size=10.8,
            )
            gap = f"{d:+.3f}".replace("-", "−") if d else "0"
            right.text(
                1.14,
                y,
                gap,
                ha="center",
                va="center",
                color=COLORS[b],
                transform=right.get_yaxis_transform(),
                size=10.6,
            )
    handles = [
        Line2D([0], [0], color=COLORS[b], marker=SHAPE[b], lw=0, ms=8, label=name)
        for b, name in [("P", "Persistence backup"), ("N", "Native tree backup")]
    ]
    handles.append(Line2D([0], [0], color=INK, marker="s", lw=0, ms=7, label="Ridge needs no backup"))
    fig.legend(
        handles=handles,
        loc="lower center",
        frameon=False,
        ncol=3,
        handlelength=1,
        columnspacing=2.35,
        handletextpad=0.45,
        borderaxespad=0.35,
        fontsize=11.5,
    )
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / "backup.pdf", metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(out / "backup.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    make(args.results, args.out)
