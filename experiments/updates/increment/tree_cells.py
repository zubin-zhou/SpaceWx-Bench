"""Optional reconstruction from OMNI2 and reissued (or original) tree predictions.

Only years needed to check the held-out histories are read. Use --last 2025
to reproduce the full-year diagnostics independently of a 2026 vintage.
The main offline analysis uses the supplied sufficient statistics.
"""
from argparse import ArgumentParser
from datetime import date
from hashlib import sha256
from pathlib import Path

import numpy as np

from locked import HERE, PLAN, load, locked, must, save, sha, verify

CALS = "872350cca5abb0d005d0ac7a9326dda10512ba5a89a6fdd620d97e6a1bc1ccb2"
MODELS = "320b9f2503d62d91092b00596c46630f604f0dc6dfe10a2e6c238f7f649c9d54"
FILES = "249172671cb598b6c96defc61a403c46bcfe85e421dd37ff040aafd522a5bf63"


def digest(a):
    v = np.ascontiguousarray(a).copy()
    if v.dtype.kind == "f":
        v[np.isnan(v)] = np.nan
    return sha256(v.tobytes()).hexdigest()


def observed(args, locks, y):
    folder = args.early if y < 1985 else args.middle if y < 2010 else (
        args.extra if y in (2010, 2026) else args.late)
    name = "omni2_2026_Jan-Sep.dat" if y == 2026 else f"omni2_{y}.dat"
    path = verify(folder/name, locks[str(y)])
    table = np.loadtxt(path, usecols=[0, 1, 2, 40, 24, 23, 16, 8], dtype="<f8")
    end = date(2026, 10, 1) if y == 2026 else date(y+1, 1, 1)
    seq = np.arange(24 * (end-date(y, 1, 1)).days)
    must(table.shape == (len(seq), 8) and np.all(table[:, 0] == y)
         and np.array_equal(table[:, 1], seq//24+1) and np.array_equal(table[:, 2], seq%24),
         "Hourly clock")
    data = table[:, 3:].copy()
    data[data == [99999, 9999, 999.9, 999.9, 999.9]] = np.nan
    must(np.isfinite(data[:, 0]).all(), "Dst must be complete")
    return data


def frozen(folder, calendar, seal, y):
    f = folder/str(y)
    receipt = f/"sealed.json"
    r = load(receipt)
    if sha(receipt) != seal:
        src = load(verify(f/"source.json", seal))
        must(r["source_receipt"] == seal and src["identity"] == r["identity"] and
             src["artifacts"]["weights.npz"] == r["artifacts"]["weights.npz"], "Reissue ancestry")
    spec = r["identity"]
    must(spec["calendar"] == calendar and spec["calendar"]["year"] == y, "Test calendar")
    must(spec["names"][6:8] == ["h48_24D", "h48_24W"] and
         spec["models"] == ["linear", "tree"] and spec["targets"][2:] == ["entry", "occupancy"],
         "Ordering")
    preds = np.load(verify(f/"predictions.npy", r["artifacts"]["predictions.npy"]), allow_pickle=False)
    must(digest(preds) == r["prediction"] and preds.shape == (calendar["n_test"], 13, 4, 2),
         "Forecast artifact")
    p = preds[:, 6:8, 2:, 1]
    must(np.all((0 <= p) & (p <= 1)), "Invalid probabilities")
    return p, sha(receipt)


def build(args):
    root = args.refresh
    locks = load(verify(root/"years.json", FILES))
    calendars = load(verify(root/"data/panel/clocks.json", CALS))
    seals = load(verify(root/"data/panel/seals.json", MODELS))
    with np.load(locked(root/"data", "panel/losses.npz"), allow_pickle=False) as src:
        counts = src["subset_n"][:, :8]
        sums = src["subset_sq"][:, :8, 0, 6:8, 2:]
    args.out.mkdir(exist_ok=False, parents=True)
    archive = observed(args, locks, 1974)[-25:]
    cells = np.zeros((args.last-1974, 14, 4, 2, 3, 5), dtype="<f8")
    verifications, max_delta = {}, 0.
    for y in range(1975, args.last+1):
        i = y-1975
        ref = calendars[str(y)]
        p, rid = frozen(args.fitted, ref, seals[f"fitted/{y}"], y)
        verifications[str(y)] = rid
        data = observed(args, locks, y)
        a = np.concatenate([archive, data])
        archive = data[-25:]
        v = np.arange(72, len(data), 3, dtype="<i8")
        keys = v + (date(y, 1, 1)-date(1963, 1, 1)).days*24
        must(digest(keys) == ref["test_keys"] and len(v) == len(p), "Alignment")
        # At the latest issue t=v-24, the last observed bin is t-2.
        z = a[v[:, None]+25 + np.arange(-97, -25)].transpose(0, 2, 1)
        must(digest(z) == ref["test_inputs"], "History")
        valid = np.isfinite(z).reshape(len(v), 5, 3, 24).all(axis=(1, 3))
        token = valid @ np.array([4, 2, 1])
        np.testing.assert_array_equal(np.bincount(token, minlength=8), counts[i])
        recent = (z[:, 0, -24:] <= -50).any(1)
        active = a[v[:, None]+25+np.arange(-48, 0), 0] <= -50
        earlier = np.lib.stride_tricks.sliding_window_view(active[:, :-1], 24, axis=1)
        event = active[:, 24:]
        enter = (event & ~earlier.any(2)).any(1)
        occupied = event.any(1)
        states = np.where(enter, 1, np.where(occupied, 2, 0))
        loss = (p - np.column_stack([enter, occupied])[:, None, :])**2
        truth_check = np.zeros_like(sums[i])
        np.add.at(truth_check, token, loss)
        err = float(np.abs(truth_check-sums[i]).max())
        max_delta = max(max_delta, err)
        must(err < 1e-8, "Reissue disagrees with historical loss")
        np.add.at(cells[i], (v//672, token%4, recent.astype(int), states),
                  np.column_stack([np.ones(len(v)), loss.reshape(len(v), 4)]))
    path = args.out/"tree.npy"
    with path.open("xb") as f:
        np.save(f, cells, allow_pickle=False)
    proof = dict(protocol=PLAN, first=1975, last=args.last,
                 rows=int(cells[..., 0].sum()), calendar=CALS, forecast_receipts=verifications,
                 max_annual_cell_loss_sum_error=max_delta, tree=sha(path),
                 full_years=digest(cells[:51]), code=sha(Path(__file__)),
                 axes=["year", "block28", "2*old_complete+new_complete", "recent_Dst_leq_-50",
                       ["quiet", "entry", "occupancy_without_entry"],
                       ["n", "D_entry", "D_occupancy", "W_entry", "W_occupancy"]])
    save(args.out/"tree.json", proof)
    print("Tree", proof["rows"], max_delta, proof["tree"], proof["full_years"])


if __name__ == "__main__":
    a = ArgumentParser(description=__doc__)
    a.add_argument("out", type=Path)
    a.add_argument("--refresh", type=Path, default=HERE.parent/"refresh")
    a.add_argument("--last", choices=[2025, 2026], type=int, default=2026)
    a.add_argument("--fitted", required=True, type=Path, help="fits/main/fitted")
    for role in ("early", "middle", "extra", "late"):
        a.add_argument("--"+role, required=True, type=Path)
    build(a.parse_args())
