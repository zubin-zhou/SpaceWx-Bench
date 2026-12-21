"""Recover the offline public study from a matched pair of checkouts. No raw observations."""
import argparse
import hashlib
import json
import posixpath
import re
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_STORED

HERE=Path(__file__).resolve().parent
SOURCES="""amplitude.py CERTIFICATE.md certificate.py clock_audit.py cohorts.py DESIGN.md
example/limits.csv example/pair.csv expand.py family.py FOLLOWUP.md inputs.json issue.py
label_demo.py midnight.py native.py physical.py precision.py profiles.py progress.json
radio.py raw_audit.py README.md regroup.py REPLAY.md requirements.txt resample.py
RESULTS.md run.py score.py second.json sensitivity.py STRESS.md TABLES.md
test_cases.py thresholds.py uncertainty.py wind.py package.py""".split()
LAUNCHER=b'''"""Check a public fraction archive and run its replay without a network connection."""
from pathlib import Path
from hashlib import sha256
import sys
import subprocess

root=Path(__file__).resolve().parent
members=set()
for line in (root/"SHA256SUMS").read_text(encoding="utf8").splitlines():
    digest,name=line.split("  ",1)
    file=(root/name).resolve()
    if not file.is_relative_to(root) or name in members or sha256(file.read_bytes()).hexdigest()!=digest:
        raise ValueError("Failed integrity check "+name)
    members.add(name)
if len(members)!=EXPECTED:
    raise ValueError("Incomplete offline kit")
if len(sys.argv)!=2:
    raise SystemExit("python -IB check.py NEW_OUT")
options=["-I"]if sys.flags.isolated else []
subprocess.run([sys.executable,"-B",*options,str(root/"experiments/fractions/run.py"),sys.argv[1]],check=True)
'''


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def verify(flag,why):
    if not flag:
        raise ValueError(why)


def collect(main,reported):
    spec=json.loads((HERE/"inputs.json").read_bytes())
    result={"experiments/fractions/"+s:(HERE/s).read_bytes()for s in SOURCES}
    for name,target in spec["main"].items():
        value=(main/name).read_bytes()
        verify(digest(value)==target,name)
        result[name]=value
    for name,expected in (("LICENSE","73267f31f46580da7d1d95ee8780a386d3678dcbd456d58a51781d92300adbc7"),
                          ("SOURCES.md","134939a0c6e10fcad934dc8ed587c7879d66952148054002b1889c7dcc1cba8b"),
                          ("docs/UPDATE-SOURCES.md","44959fe97da2dd2bb415669b57fddf8fb988ba386bdd097d058aada1b5f33740")):
        raw=(main/name).read_bytes()
        verify(digest(raw)==expected,"Changed parent source note")
        if name.endswith(".md"):
            base="https://github.com/ZubinZhou/SpaceWx-Bench/blob/"+spec["code"]+"/"
            def pin(match):
                key=match.group(1)
                if key.startswith(("http:","https:","#","mailto:")):
                    return match.group(0)
                return "]("+base+posixpath.normpath(posixpath.join(posixpath.dirname(name),key))+")"
            raw=re.sub(r"\]\(([^)]+)\)",pin,raw.decode("utf8")).encode("utf8")
        result[name]=raw
    for folder,file,sig in (("initial","verification.json","b587633f35cc478954a63bab60609aba31fa001ab6ab9a3861010f0d9aa23361"),
                            ("second","follow.json","dfb7d8d2b942bcf07518e3c7b33ea051dbd1362958b77e6a48383bc5b35cbb46"),
                            ("final","final.json","80419cf868cfed084dddd84763ea49a9f0d5f0bef98f86fe12cb00dc3ec83d11")):
        head=(reported/folder/file).read_bytes()
        verify(digest(head)==sig,"Table receipt")
        result[f"reported/{folder}/{file}"]=head
        for name,expected in json.loads(head)["files"].items():
            blob=(reported/folder/name).read_bytes()
            verify(digest(blob)==expected,name)
            result[f"reported/{folder}/{name}"]=blob
    for name,sig in (("groups.csv","cbefcbd59c63b92ae3404a8a2776f8a8834a17f5554ef18c7c221c04cf269e76"),
                     ("choices.csv","0425513a0473001bbc00d7b6f40c3c07c9a92f71564e40dc0a8aa5e97deb287c")):
        blob=(reported/name).read_bytes()
        verify(digest(blob)==sig,"Physical sums or keys")
        result["reported/"+name]=blob
    result["README.md"]=b"""# SpaceWx-Bench, four update tests

Read the [guide](experiments/fractions/README.md) and [findings](experiments/fractions/RESULTS.md).

Use CPython 3.11 on x86-64 Linux or Windows. Install the two pinned packages in an isolated environment.
Run from the directory containing this file with a new output directory.

    python -m pip install --require-hashes -r experiments/fractions/requirements.txt
    python -IB check.py out

See [conditions of use](SOURCES.md), [bulletin credits](docs/UPDATE-SOURCES.md) and [code license](LICENSE).
The public check replays D4/D5 decisions and grouped D1/D3 results. It does not refit from original observations.
"""
    result["check.py"]=LAUNCHER.replace(b"EXPECTED",str(len(result)+1).encode("ascii"))
    result["SHA256SUMS"]="".join(digest(v)+"  "+k+"\n"for k,v in sorted(result.items())).encode("utf8")
    return result


def package(main,reported,out):
    files=collect(main,reported)
    with ZipFile(out,"x",compression=ZIP_STORED)as z:
        for name,data in sorted(files.items()):
            meta=ZipInfo(name,date_time=(2026,12,15,0,0,0))
            meta.create_system=3
            meta.external_attr=0o100644<<16
            z.writestr(meta,data)
    print(len(files),"files",out.stat().st_size,"bytes",digest(out.read_bytes()))


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("reported",type=Path)
    ap.add_argument("out",type=Path)
    ap.add_argument("--main",type=Path,default=HERE.parents[1])
    args=ap.parse_args()
    package(**vars(args))
