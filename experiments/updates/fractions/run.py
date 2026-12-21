"""Reproduce the four-task extension. Read README.md for public and full modes."""
import argparse
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
MANIFESTS=(("initial","verification.json","b587633f35cc478954a63bab60609aba31fa001ab6ab9a3861010f0d9aa23361"),
           ("second","follow.json","dfb7d8d2b942bcf07518e3c7b33ea051dbd1362958b77e6a48383bc5b35cbb46"),
           ("final","final.json","80419cf868cfed084dddd84763ea49a9f0d5f0bef98f86fe12cb00dc3ec83d11"))
PUBLIC=("cee450933b7283d63c7e5fbffde68334534767d9dd78c8768da5fd5d12c275c0",
        "5f7c0fd9c3d10cfb8db8fc249edef568cf0f829658fb878d4086771b083054c2",
        "3abcbd7956d71ab686c5c0734093c996bea1901e67b9b410f47fdbe041f241cc")


def digest(f):
    return sha256(f.read_bytes()).hexdigest()


def verify(flag,why):
    if not flag:
        raise ValueError(why)


def check(path,expected):
    verify(digest(path)==expected,"Digest mismatch "+path.name)


def validate(folder,manifest,wanted):
    check(folder/manifest,wanted)
    files=json.loads((folder/manifest).read_bytes())["files"]
    verify(set(files)=={f.name for f in folder.glob("*.csv")},"Unlisted table")
    for name,sig in files.items():
        check(folder/name,sig)
    return len(files)


def run(script,*args):
    env=dict(os.environ,OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",OMP_NUM_THREADS="1",
             NUMEXPR_NUM_THREADS="1",PYTHONDONTWRITEBYTECODE="1")
    cmd=[sys.executable,"-B"]
    if sys.flags.isolated:
        cmd.append("-I")
    cmd.extend([str(HERE/script),*map(str,args)])
    subprocess.run(cmd,env=env,check=True)


def save(f,data):
    with f.open("x",encoding="utf8",newline="\n") as io:
        json.dump(data,io,indent=2,sort_keys=True)
        io.write("\n")


def compare(expected,actual):
    count=0
    for file in sorted(actual.glob("*.csv")):
        counterpart=expected/file.name
        if digest(file)==digest(counterpart):
            continue
        def selected(path):
            with path.open(encoding="utf8",newline="")as io:
                return [{k:v for k,v in r.items() if v!=""}for r in csv.DictReader(io) if r["task"]in ("Kp","X")]
        a,b=selected(counterpart),selected(file)
        verify(a==b and b!=[],"Non-reproduced observations or numbers "+file.name)
        count+=len(a)
    return count


def replay(main,reference,out,materials=None,kit=None,cache=None,registered=None):
    import numpy,threadpoolctl
    verify(sys.version_info[:2]==(3,11) and numpy.__version__=="2.2.6" and threadpoolctl.__version__=="3.6.0",
           "Use the pinned CPython 3.11 environment")
    raw=bool(kit)
    full=bool(registered)
    verify(bool(materials)==bool(cache)==raw and (raw or not full),"Supply all raw options together")
    verify(sum(validate(reference/key,manifest,sig)for key,manifest,sig in MANIFESTS)==49,"Published tables")
    check(reference/"groups.csv","cbefcbd59c63b92ae3404a8a2776f8a8834a17f5554ef18c7c221c04cf269e76")
    check(reference/"choices.csv","0425513a0473001bbc00d7b6f40c3c07c9a92f71564e40dc0a8aa5e97deb287c")
    out.mkdir(parents=True)
    run("test_cases.py")
    run("certificate.py","seal",HERE/"example/pair.csv",out/"example.json")
    run("certificate.py","verify",HERE/"example/pair.csv",out/"example.json",HERE/"example/limits.csv",out/"proof.json")
    check(out/"proof.json","37a14a70e830b977c33dca86630b2ea8cd9c25887f5e7b302625ca46d5aa3dce")
    issued,mid,amp=(out/v for v in ("issued","midnight","amp"))
    initial,second,final=(out/v for v in ("initial","second","final"))
    flags=["--registered",registered,"--full",materials] if full else []
    run("issue.py",main,issued,*flags)
    run("midnight.py",main,mid)
    run("amplitude.py",main,issued,amp)
    run("label_demo.py","prepare",mid/"midnight.csv",out/"services")
    if raw:
        run("native.py",main,materials,kit,cache,reference/"choices.csv",out/"native")
        run("raw_audit.py",main,kit,cache,out/"native",out/"native",out/"raw.json")
        check(out/"raw.json","12270ebf0be58aec0d6634331c1f14979ec8ea3ffdf88b6e7c4451e7ea481f1c")
    if full:
        run("wind.py",main,materials,registered,kit,cache,out/"wind")
        run("cohorts.py",registered,materials,issued,out/"wind",out/"groups")
        check(out/"groups/groups.csv",digest(reference/"groups.csv"))
    def mode(k):
        return (flags+([] if k=="initial"else ["--refit",out/"wind"]))if full else ["--supplement",reference/k]
    run("score.py",main,issued,initial,*mode("initial"))
    run("expand.py",main,issued,mid,initial,second,*mode("second"))
    run("sensitivity.py",main,issued,mid,initial,second,amp,final,*mode("final"))
    count=0
    mixed=0
    for i,(key,manifest,sig)in enumerate(MANIFESTS):
        count+=validate(out/key,manifest,sig if full else PUBLIC[i])
        mixed+=compare(reference/key,out/key)
    run("clock_audit.py",main,issued,mid,second,final,out/"clock.json")
    check(out/"clock.json","65168bc7e95c1ddfb2161596e24062d8c540ea928f7db059fa1b297f0a3c991c")
    run("regroup.py",reference/"groups.csv",out/"regrouped","--results",reference/"final")
    check(out/"regrouped/physical_points.csv","3a467aff4ffc41498eab4dca59391a5bdc9b6d00810f506d505c9297a74c57d9")
    run("label_demo.py","score",main,out/"services",out/"labels")
    check(out/"labels/summary.json","5e08f2420fdca294ebc20999b6d34844bb50c49fd3964ffd70796e3727cfef94")
    run("precision.py",main,issued,mid,amp,reference/"final",out/"precision.json")
    check(out/"precision.json","14925664d0e09eeabe344273e057873ede4cfc18fb8c3303eba4fe9fffa7f05f")
    answer=dict(status="verified",label_certificates=16,critical_values_rebuilt=2,level="full" if full else "raw" if raw else "public",
        original_table_digests=49,replayed_table_files=count,matched_rows_in_mixed_tables=mixed,
        simulations="refit plus full registered replay" if full else
                    "refit plus grouped replay" if raw else "grouped sums and stored maxima",
        observation_reconstruction=raw,physical_points=72,public_points=102,settings=2,
        integrity_tests=19,clock_checks=json.loads((out/"clock.json").read_bytes()),
        physical_checks=json.loads((out/"regrouped/groups_check.json").read_bytes()))
    verify(count==(49 if full else 34),"Replay depth")
    save(out/"receipt.json",answer)
    print(answer["level"],count,"table files",digest(out/"receipt.json"))


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out",type=Path)
    ap.add_argument("--main",type=Path,default=HERE.parents[1])
    ap.add_argument("--reference",type=Path,default=HERE.parents[1]/"reported")
    for key in ("materials","kit","cache","registered"):
        ap.add_argument("--"+key,type=Path)
    replay(**vars(ap.parse_args()))
