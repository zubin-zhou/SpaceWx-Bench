"""Build the offline increment kit from this checkout only. No network or Git calls."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]
DIR = "experiments/increment/"
PROGRAMS = """audit_fits audit_radio audit_raw audit_storm demonstrate estimate example locked negatives
package participant replay review score_radio score_storm stress_radio supply support_radio translate
tree_cells uncertainty wind_support""".split()
DOCS = ("README.md","protocol.md","stability.md","support.md","expected.json","requirements.txt","refit.txt")
TOP = """# SpaceWx-Bench · Conditional forecast updates

The full study concerns the value of issuing a forecast at a fixed deadline.
This additional archive focuses on two questions. Whose data support a
geomagnetic ranking? Can a prediction improve a model without beating persistence?

Read the [guide and numerical results](experiments/increment/README.md). From
the extracted folder, in CPython 3.11 with NumPy 2.2.6, run

~~~sh
python -B experiments/increment/replay.py run
~~~

Use a new output directory. No network calls or raw provider archives are
needed for this path. Run only after checking the ZIP digest against the
publication. See the guide for hashed wheel installation, the optional D6
refit and additional D2 data required for the upstream reconstruction.

The MIT [license](LICENSE) applies to software. All data sources retain
their original terms. Credited providers and study dates are in the guide.
"""


def members():
    control = json.loads((ROOT/DIR/"expected.json").read_bytes())
    entries = ["LICENSE",*(DIR+x for x in DOCS),*(DIR+x+".py" for x in PROGRAMS)]
    result = {p:(ROOT/p).read_bytes() for p in entries}
    for name, digest in control["inputs"].items():
        key = "experiments/"+name
        if ".." in name or "\\" in name or name.startswith("/") or key in result:
            raise ValueError(key)
        value = (ROOT/key).read_bytes()
        if sha256(value).hexdigest() != digest:
            raise ValueError(f"Source mismatch {key}")
        result[key]=value
    result["README.md"] = TOP.encode("utf-8")
    result["SHA256SUMS"] = "".join(sha256(v).hexdigest()+"  "+k+"\n"
                                     for k,v in sorted(result.items())).encode("ascii")
    return result


def build(out):
    files = members()
    with ZipFile(out,"x") as z:
        for k,v in sorted(files.items()):
            h = ZipInfo(k, date_time=(1980,1,1,0,0,0))
            h.create_system = 3
            h.external_attr = 0o100644 << 16
            z.writestr(h,v,compress_type=ZIP_DEFLATED,compresslevel=6)
    with ZipFile(out) as z:
        if z.namelist()!=sorted(files) or any(z.read(s)!=files[s] for s in files):
            raise ValueError("Round trip")
    print(len(files),sha256(out.read_bytes()).hexdigest(),out.name)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    build(p.parse_args().out)
