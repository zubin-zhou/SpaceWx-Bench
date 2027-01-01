"""Render the selection comparison from the D1 and D3 calendar audit summaries."""
import argparse
import json
from pathlib import Path
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle


def collect(d1, d3):
    data = json.loads(d1.read_bytes())["strata"]["calendar"]
    count = data["counts"]
    yield ("D1   Wind", "nT", count["incomplete"], count["incomplete_verified"],
           count["complete_verified"], data["added_minus_retained"]["mean"])
    directions = json.loads(d3.read_bytes())["directions"]
    for tag, title in (("solo", "D3   Solar Orbiter"), ("psp", "D3   Parker Solar Probe")):
        task = directions[tag]
        group = task["strata"]["added"]
        yield (title, "km/s", group["eligible"], group["verified"],
               task["strata"]["legacy"]["verified"],
               task["measured_difficulty"]["added_minus_legacy"]["constant"])


def render(d1, d3, out):
    navy, teal, grey = "#18374f", "#05776e", "#4f6473"
    muted, pale, border = "#8fa5b5", "#d6e1eb", "#c4d3de"
    mpl.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "text.color": navy})
    fig = plt.figure(figsize=(11.8, 4.6), dpi=160, facecolor="white")
    fig.text(.035, .889, "Are the excluded cases harder to predict?", size=17, weight="bold")
    fig.text(.035, .812, "Same reference for both groups     ·     Only measured targets enter the error comparison",
             size=11, color=grey)
    fig.text(.035, .708, "Excluded by input rules", size=12, weight="bold")
    fig.text(.372, .708, "Reference RMSE", size=12, weight="bold")
    fig.text(.605, .708, "Excluded − retained   (95% interval)", size=12, weight="bold")
    fig.text(.035, .652, "■  Measured", size=9.6, color=teal, weight="bold")
    fig.text(.153, .652, "■", size=9.6, color=pale)
    fig.text(.172, .652, "Missing target", size=9.6, color=grey)
    fig.text(.461, .652, "Retained", size=9.6, ha="right", color=grey)
    fig.text(.561, .652, "Excluded", size=9.6, ha="right", color=grey)
    fig.text(.605, .652, "Lower error", size=9.6, color=grey)
    fig.text(.6915, .652, "0", ha="center", size=9.6, color=grey)
    fig.text(.778, .652, "Higher error", size=9.6, ha="right", color=grey)
    for y in (.625, .486, .347, .208):
        fig.add_artist(Line2D((.035, .965), (y, y), color=border, lw=.65))
    for i, (title, unit, total, measured, retained, contrast) in enumerate(collect(d1, d3)):
        y = .555 - .139 * i
        n1 = contrast.get("n_a", contrast.get("a_n"))
        n2 = contrast.get("n_b", contrast.get("b_n"))
        if (n1, n2) != (measured, retained) or not 0 < measured <= total:
            raise ValueError(f"Check the samples for {title}")
        fig.text(.035, y + .014, title, size=10.2)
        fig.text(.339, y + .014, f"{measured} / {total}", ha="right", size=10, weight="bold", color=teal)
        fig.add_artist(Rectangle((.035, y - .041), .304, .026, color=pale, lw=0))
        fig.add_artist(Rectangle((.035, y - .041), .304 * measured / total, .026, color=teal, lw=0))
        fmt = ".2f" if unit == "nT" else ".1f"
        for pos, key, n in ((.461, "b_rmse", retained), (.561, "a_rmse", measured)):
            fig.text(pos, y + .007, format(contrast[key], fmt), ha="right", size=10.7)
            fig.text(pos, y - .043, f"n = {n}", ha="right", color=grey, size=9.3)
        estimate = contrast["delta_rmse"]
        lo, hi = contrast["ci95"]
        limit = 3.3 if unit == "nT" else 43
        if not -limit <= lo <= estimate <= hi <= limit:
            raise ValueError("Check the plotting range")
        ax = fig.add_axes((.605, y - .045, .173, .090))
        ax.set(xlim=(-limit, limit), ylim=(-1, 1))
        ax.axvline(0, color=muted, linewidth=1.3)
        color = teal if hi < 0 or lo > 0 else navy
        ax.plot((lo, hi), (0, 0), lw=2.4, color=color, solid_capstyle="butt")
        ax.plot(estimate, 0, marker="o", color=color, ms=6.5)
        ax.axis("off")
        delta = format(estimate, "+" + fmt).replace("-", "−")
        bounds = f"[{lo:{fmt}}, {hi:{fmt}}]".replace("-", "−")
        fig.text(.801, y + .007, f"{delta} {unit}", weight="bold", color=color, size=10.4)
        fig.text(.801, y - .043, bounds, color=grey, size=9.7)
    fig.text(.035, .123, "D1 uses the training mean for each year (nT). D3 uses 400 km/s at the named test spacecraft.", color=grey, size=9.8)
    fig.text(.035, .065, "Separate scales for D1 and D3. Intervals resample 27-day blocks for D1 and whole orbits for D3.", color=grey, size=9.8)
    fig.savefig(out)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("d1", type=Path)
    parser.add_argument("d3", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    render(args.d1, args.d3, args.out)
