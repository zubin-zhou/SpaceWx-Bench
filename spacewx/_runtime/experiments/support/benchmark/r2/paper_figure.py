"""CSV and figure rendering shared by the public paper diagnostic."""

import csv

import numpy as np


SURYA = "surya_plus_scalar_ridge"
FAST = ">=550"
BOOTSTRAP = {"c1": "27_day_calendar", "c2": "28_day_calendar"}


def coverage_totals(coverage):
    return {
        "origins": coverage["n"],
        "fast_wind_origins": coverage["by_speed_bin_km_s"].get(FAST, 0),
        "associated_dst_episodes": coverage["associated_dst_episodes"],
    }


def write_csv(path, tasks):
    fields = ("task", "scope", "comparison", "model", "reference", "n_origins", "n_fast_wind_origins",
              "n_associated_dst_episodes", "n_carrington_rotations", "model_rmse_nt", "reference_rmse_nt",
              "delta_rmse_nt", "paired_interval", "low_95_nt", "high_95_nt")
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for task, result in tasks.items():
            baseline = result["registered_baseline"]
            for scope in ("public", "surya_common"):
                panel = result[scope]
                scores = panel["scores"]["pooled"]
                coverage = panel["coverage"]
                totals = coverage_totals(coverage)
                common_fields = dict(task=task, scope=scope, n_origins=totals["origins"],
                                     n_fast_wind_origins=totals["fast_wind_origins"],
                                     n_associated_dst_episodes=totals["associated_dst_episodes"],
                                     n_carrington_rotations=coverage["carrington_rotations"])
                writer.writerow(dict(common_fields, comparison="registered_baseline", model=baseline,
                                     model_rmse_nt=scores["rmse_nt"][baseline]))
                pairs = {name: (name, baseline) for name in scores["rmse_nt"] if name != baseline}
                pairs.update({name: tuple(name.split("_minus_")) for name in scores["contrasts"] if "_minus_" in name})
                for name, delta in scores["contrasts"].items():
                    model, reference = pairs[name]
                    ci = delta["paired_intervals"][BOOTSTRAP[task]]["delta_rmse_ci95_nt"]
                    writer.writerow(dict(common_fields, comparison=name, model=model, reference=reference,
                                         model_rmse_nt=scores["rmse_nt"][model],
                                         reference_rmse_nt=scores["rmse_nt"][reference],
                                         delta_rmse_nt=delta["delta_rmse_nt"], paired_interval=BOOTSTRAP[task],
                                         low_95_nt=ci[0], high_95_nt=ci[1]))


def draw_figure(directory, tasks):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    ink, neutral, blue, coral = "#1F2937", "#69778A", "#17638A", "#AE4F3F"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.labelsize": 8,
                         "axes.titlesize": 9, "text.color": ink, "axes.labelcolor": ink,
                         "xtick.color": ink, "ytick.color": ink, "pdf.fonttype": 42,
                         "axes.spines.top": False, "axes.spines.right": False})
    fig = plt.figure(figsize=(7.2, 4.04))
    left, width = .183, .329
    bottoms = (.627, .168)
    heights = (.279, .257)
    for i, (task, title) in enumerate((("c1", r"(a) Wind $|B|$ at +72 h"), ("c2", "(b) Dst at +24 h"))):
        data = tasks[task]
        axis = fig.add_axes((left, bottoms[i], width, heights[i]))
        axis.set_title(title, loc="left", fontweight="bold", pad=8)
        common = data["surya_common"]["scores"]["pooled"]
        baseline = data["registered_baseline"]
        baseline_name = "Wind Ridge" if task == "c1" else "Scalar tree"
        scores = (data["public"]["scores"]["pooled"]["rmse_nt"][baseline],
                  common["rmse_nt"][baseline], common["rmse_nt"][SURYA])
        axis.plot([scores[1], scores[2]], [1, 0], color="#D0D9E4", linewidth=1.2, zorder=1)
        for val, y, color, marker in zip(scores, (2, 1, 0), (neutral, blue, coral), ("o", "o", "D")):
            axis.scatter(val, y, s=30, color=color, marker=marker, zorder=2)
            axis.annotate(f"{val:.3f}", (val, y), xytext=(6, 0), textcoords="offset points",
                          va="center", color=color, fontsize=8)
        axis.set_yticks((2, 1, 0), [f"{baseline_name}\nall public origins", f"{baseline_name}\nshared origins",
                                     "Surya + scalars\nshared origins"])
        axis.tick_params(axis="y", length=0, pad=5)
        low, high = min(scores), max(scores)
        axis.set_xlim(low - .17 * (high - low), high + .28 * (high - low))
        if task == "c2":
            axis.set_xticks((20.2, 20.5, 20.8, 21.1, 21.4))
        axis.set_ylim(-.46, 2.46)
        axis.spines[["left", "bottom"]].set_color("#D0D9E4")
        axis.spines["left"].set_visible(False)
        axis.grid(axis="x", color="#E8EDF2", linewidth=.8)
        axis.set_axisbelow(True)
        delta = common["contrasts"][SURYA]
        lower, upper = delta["paired_intervals"][BOOTSTRAP[task]]["delta_rmse_ci95_nt"]
        fig.text(left + width / 2, bottoms[i] - .061, "RMSE (nT)", ha="center", va="top")
        info = f"Paired Δ {delta['delta_rmse_nt']:+.3f} nT   ·   95% CI [{lower:+.3f}, {upper:+.3f}]"
        fig.text(left, bottoms[i] - .105, info.replace("-", "−"), fontsize=7.1, va="top")

    coverage = fig.add_axes((.667, .168, .292, .738))
    coverage.set_title("(c) Retained coverage", loc="left", fontweight="bold", pad=8)
    metrics = ("origins", "fast_wind_origins", "associated_dst_episodes")
    positions = np.asarray((2.6, 1.4, .2))
    for task, offset, color, label in (("c1", .18, blue, "C1"), ("c2", -.18, coral, "C2")):
        items = [tasks[task]["coverage_retention"][key] for key in metrics]
        fractions = [item["fraction"] for item in items]
        coverage.barh(positions + offset, fractions, height=.26, color=color, label=label)
        for y, value, item in zip(positions + offset, fractions, items):
            coverage.annotate(f"{item['common_n']:,}/{item['public_n']:,}", (value, y), xytext=(4, 0),
                              textcoords="offset points", va="center", color=color, fontsize=7.6)
    coverage.set_yticks(positions, ("All origins", "Fast wind\n≥550 km/s", "Associated\nDst episodes"))
    coverage.set_xlim(0, 1.06)
    coverage.set_ylim(-.18, 3.2)
    coverage.set_xticks((0, .25, .5, .75, 1))
    coverage.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    coverage.tick_params(axis="y", length=0, pad=5)
    coverage.grid(axis="x", color="#E8EDF2", linewidth=.8)
    coverage.set_axisbelow(True)
    coverage.spines[["left", "bottom"]].set_color("#D0D9E4")
    coverage.set_xlabel("Fraction of public cohort", labelpad=4)
    coverage.legend(loc="upper left", frameon=False, ncols=2, columnspacing=1, handlelength=1.1,
                    borderaxespad=.25, fontsize=8)
    fig.savefig(directory / "coverage_bias.pdf", metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(directory / "coverage_bias.png", dpi=300)
    plt.close(fig)
