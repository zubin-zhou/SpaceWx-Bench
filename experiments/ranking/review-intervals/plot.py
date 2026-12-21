"""Draw the decision ceiling and rates for all four task panels."""

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib import colors
from matplotlib.patches import Rectangle

INK = "#153448"
SLATE = "#4F6577"
TEAL = "#006F65"
PALE = "#E9F0F2"
ORANGE = "#A94518"
GRID = "#C3D4D9"


def table(path, controls=False):
    with path.open(encoding="utf8", newline="") as f:
        return {
            (r["panel"], r["phase"]): {k: int(v) for k, v in r.items() if v.isdigit()}
            for r in csv.DictReader(f)
            if r["days"] == "0"
            and r["spec"] == "base"
            and r["sample"] == "all"
            and (not controls or r["initially_unresolved_policies"] == "0")
        }


def draw(source, other, out):
    rows = table(source)
    controls = table(other, True)
    keys = [("D3", "00"), ("D3", "others"), ("wind", "grid"), ("dst", "grid")]
    for k in keys:
        for col in ("length", "empirical", "width", "unresolved"):
            if rows[k][col] != controls[k][col]:
                raise ValueError("Mismatched recovery tables")
    first = rows[keys[0]]
    n = first["unresolved"]
    feasible = n - first["impossible"]
    actual = first["hindsight"]
    if n != 443 or first["windows"] != 3308:
        raise ValueError("Check the D3 summary")
    plt.rcParams.update(
        {"font.family": "DejaVu Sans", "text.color": INK, "font.size": 12, "pdf.fonttype": 42}
    )
    fig = plt.figure(figsize=(11.8, 3.78))
    a = fig.add_axes([0.006, 0.035, 0.309, 0.946])
    b = fig.add_axes([0.345, 0.035, 0.65, 0.946])
    for ax in (a, b):
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.axis("off")
    a.text(0.005, 0.94, "(a)  D3 at 00 UTC", weight="bold", fontsize=14)
    a.text(0.005, 0.824, "One reading per unresolved window", fontsize=12, color=SLATE)
    y = 0.692
    for i, (label, q, col) in enumerate(
        [
            ("Unresolved", n, SLATE),
            ("Possible for some value", feasible, "#37719B"),
            ("Possible with actual data", actual, TEAL),
        ]
    ):
        a.text(0.005, y, label, va="center")
        a.text(0.985, y, f"{q:,}", weight="bold", ha="right", va="center", color=col)
        a.add_patch(Rectangle((0.005, y - 0.1), 0.98, 0.052, facecolor=PALE))
        a.add_patch(Rectangle((0.005, y - 0.1), 0.98 * q / n, 0.052, facecolor=col))
        y -= 0.258
    b.text(
        0.0, 0.94, "(b)  Unresolved windows settled by one reading (%)", weight="bold", fontsize=14
    )
    labels = ["D3  00 UTC", "D3  other hours", "D1  Wind", "D2  Dst"]
    names = ["Width", "Length", "Median", "Empirical", "Best"]
    fields = ["width", "length", "median_margin", "empirical", "hindsight"]
    step = 0.137
    x = 0.377
    b.text(0.0, 0.806, "Schedule", color=SLATE, weight="bold")
    b.text(0.295, 0.806, "Count", ha="right", color=SLATE, weight="bold")
    for j, label in enumerate(names):
        b.text(x + step * j, 0.806, label, va="baseline", ha="center", color=SLATE, weight="bold")
    b.plot([0, 0.994], [0.758, 0.758], lw=1, c=GRID)
    cmap = colors.LinearSegmentedColormap.from_list("rate", ["#F2F6F8", "#C3E2DE", TEAL])
    for i, key in enumerate(keys):
        h = 0.667 - i * 0.154
        r = rows[key]
        b.text(0.0, h, labels[i], va="center")
        b.text(0.295, h, f"{r['unresolved']:,}", ha="right", va="center")
        for j, field in enumerate(fields):
            q = r[field] if field == "hindsight" else controls[key][field]
            val = 100 * q / r["unresolved"]
            pos = x + j * step
            if val > 60:
                raise ValueError("Update color scale")
            b.add_patch(
                Rectangle(
                    (pos - step * 0.48, h - 0.072), step * 0.96, 0.144, facecolor=cmap(val / 60)
                )
            )
            b.text(
                pos,
                h,
                f"{val:.1f}",
                color=("white" if val > 47 else INK),
                weight="bold",
                ha="center",
                va="center",
            )
    b.text(
        0.0,
        0.043,
        "Best uses the hidden values. Other rules select before seeing them.",
        color=SLATE,
        fontsize=11.7,
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out.with_suffix(".pdf"), metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(out.with_suffix(".png"), dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--summary", type=Path, required=True)
    p.add_argument("--controls", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    draw(a.summary, a.controls, a.out)
