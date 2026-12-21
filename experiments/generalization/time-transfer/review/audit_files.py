"""Input identities, clocks, and policy-completed forecasts for the one-hour study."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
D3 = HERE.parent
ROOT = D3.parents[1]
DESIGN = "00ef5cb09d9faac6cfd1146793eff346ad7bdd4a76d111c61f3c8e8b259dbf9d"
sys.path.insert(0, str(D3))
sys.path.insert(0, str(ROOT/"benchmark"))
from data import PANELS, hour, stamp
from forecast import stream


LENGTHS = (7, 27)
RULES = ("width", "constant", "last", "unweighted", "variance")
METHODS = RULES + ("uniform", "informative")
LOSSES = ("mse","mae")
TOL = 1.e-9
LIMITS = (125.,1000.)


def check(ok, why):
    if not ok:
        raise ValueError(why)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def data(path):
    return json.loads(path.read_bytes())


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def write(path, rows):
    with path.open("x", encoding="utf8", newline="") as f:
        dst = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        dst.writeheader()
        dst.writerows(rows)


def save(path, obj):
    with path.open("x", encoding="utf8", newline="\n") as f:
        f.write(json.dumps(obj, indent=2, allow_nan=False)+"\n")


def cli(doc):
    p = argparse.ArgumentParser(description=doc)
    p.add_argument("--run", type=Path, required=True, help="Completed CPU replay")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--cache", type=Path, help="Defaults to RUN/inputs")
    a = p.parse_args()
    a.cache = a.cache or a.run/"inputs"
    a.panel = a.run/"transfer"
    check(sha(D3/"review-design.md") == DESIGN, "Review plan changed")
    record = data(a.run/"verification.json")
    check(record["status"] == "passed", "Finish the replay first")
    for k in ("scoring","recovery","winner-check"):
        name = "transfer/"+k+".json"
        check(sha(a.run/name) == record["proofs"][name], "Original proof changed")
    prior = data(a.panel/"scoring.json")
    check(sha(a.panel/"forecast-seal.json") == prior["forecast_seal_sha256"], "Forecast seal")
    for receipt in ("scoring","recovery"):
        for key, value in data(a.panel/(receipt+".json"))["outputs"].items():
            check(sha(a.panel/key) == value, "Original output changed")
    return a


def panel_inputs(a, panel):
    name = panel+"-issuance-local.csv"
    check(sha(a.panel/name)==data(a.panel/"forecast-seal.json")["files"][name], "Changed issuance")
    rows = read(a.panel/name)
    t = np.array([hour(r["target_utc"]) for r in rows], np.int64)
    check(np.all(np.diff(t)>0) and all(stamp(z-24) == r["issue_utc"] for r,z in zip(rows,t)),
          "Forecast times")
    group = np.array([r["group"] if panel != "pvo" else "pvo" for r in rows])
    _,g = np.unique(group, return_inverse=True)
    def columns(names):
        return np.array([[float(r[k] or "nan") for k in names] for r in rows])
    f = columns(("relaxed","strict","median"))
    fallback = columns(("constant","last"))
    p = np.where(np.isfinite(f[:,None,:]), f[:,None,:], fallback[:,:,None])
    check(p.shape == (len(t),2,3) and np.isfinite(p).all(), "Missing service forecast")
    return t, g.astype(np.int64), p


def observed(cache, panel):
    return stream(cache/"transfer", panel)[0]


def weights(g):
    _, codes, sizes = np.unique(g,return_inverse=True,return_counts=True)
    return 1./(len(sizes)*sizes[codes])


def matrix(t, days):
    # At most one opportunity per calendar day on each phase.
    idx = np.arange(len(t))[:,None] + np.arange(days)
    take = np.minimum(idx,len(t)-1)
    active = (idx < len(t)) & (t[take] < t[:,None] + 24*days)
    check(active[:,0].all() and np.all(np.diff(t) >= 24), "Daily windows")
    return take, active


def choice_digest(arrays):
    """Zip metadata can vary across machines. Hash the named integer arrays in order."""
    h = hashlib.sha256()
    for key in sorted(arrays):
        m = arrays[key]
        check(m.ndim == 2 and m.shape[1] == len(RULES)+3 and m.dtype.str == "<i8",
              "Choice schema")
        h.update(key.encode("ascii")+b"\0"+m.tobytes("C"))
    return h.hexdigest()


def load_choices(a):
    path = a.out/"choices-local.npz"
    receipt = data(a.out/"choice-seal.json")
    check(receipt["plan"] == DESIGN and sha(path) == receipt["choices"]
          and receipt["forecasts"] == sha(a.panel/"forecast-seal.json"), "Choice seal")
    with np.load(path,allow_pickle=False) as src:
        choices = {key:src[key] for key in src.files}
        check(len(choices) == len(src.files) and len(choices) == 192
              and choice_digest(choices) == receipt["integer_sha256"], "Changed selections")
    return choices
