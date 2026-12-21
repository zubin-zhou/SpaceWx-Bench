"""Secondary uncertainty check after the pointwise and delay results were known.

Use zero additional delay. Include all 14 comparisons for each of two periods.
Align resamples on target dates across clocks, leads, and products. Within a
year sample contiguous disjoint calendar blocks with replacement. Use independent
draws across years. Use a joint critical value over all 28 standardized errors,
separately for two choices of block length. This is descriptive, post hoc.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bounds import SCALE, argparse, np, open_inputs, require, write
from audit import score, load


def estimate(days, span):
    rng = np.random.default_rng(141461)
    n, q = days.shape
    sims = np.zeros((10000, q+1))
    boundaries = (0, 365, 731, 1096) if n == 1096 else (0, 273)
    for left, right in zip(boundaries, boundaries[1:]):
        idx = np.arange(left, right, span)
        sizes = np.diff(np.r_[idx, right])
        mat = np.column_stack((np.add.reduceat(days[left:right], idx-left, axis=0), sizes))
        draws = rng.integers(len(idx), size=(10000, len(idx)))
        for j in range(len(idx)):
            sims += mat[draws[:, j]]
    return sims[:, :-1]/sims[:, -1:]


def run(root, freeze, summary, out):
    panel, truth = open_inputs(root, freeze)
    names = load(summary)
    seq = []
    for span in (28, 56):
        entries, samples = [], []
        for period in ("2023-25", "2026"):
            values, scales = [], []
            for row in names:
                if row["period"] != period:
                    continue
                task = row["task"]
                v = []
                for date, slots in panel[row["clock"]]:
                    if (date < "2026") != (period == "2023-25"):
                        continue
                    y = truth[date]
                    obs = [y["D6"]] if task.startswith("D6") else y["D4"]+[y["D5"]]
                    v.append(sum(score(task, slots, obs, [0]*4)[0]))
                require(sum(v) == int(row["numerator"]), "Base contrast")
                values.append(v)
                scales.append(SCALE[task]*(8 if task == "D4" else 1))
                entries.append(row)
            samples.append(estimate(np.array(values).T, span)/np.array(scales))
        # The pointwise streams start at the same seed. Randomly re-pair the
        # disjoint eras to approximate independent resampling across them.
        np.random.default_rng(57111).shuffle(samples[-1])
        draws = np.hstack(samples)
        center = np.array([int(r["numerator"])/(int(r["scale"])*int(r["cells"])) for r in entries])
        sd = draws.std(axis=0, ddof=1)
        require(len(entries) == 28 and np.all(sd > 0), "Family")
        critical = np.quantile(np.max(np.abs((draws-center)/sd), axis=1), .95)
        for k, row in enumerate(entries):
            a, b = np.quantile(draws[:, k], [.025, .975])
            if span == 28:
                require(abs(a-float(row["low"])) + abs(b-float(row["high"])) < 1e-9, "Pointwise")
            seq.append(dict(task=row["task"], clock=row["clock"], period=row["period"], span=span,
                            delta=center[k], low=a, high=b, sd=sd[k], critical=critical,
                            family_low=center[k]-critical*sd[k], family_high=center[k]+critical*sd[k]))
    write(out.parent, out.name, seq)
    print(len(seq), "family checks", sum(r["family_low"]*r["family_high"] > 0 for r in seq),
          "excluding zero")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for z in ("freeze", "summary", "out"):
        p.add_argument(z, type=Path)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    a = p.parse_args()
    run(a.root, a.freeze, a.summary, a.out)
