"""D2 rolling-origin stress test. First make clocks. Acquire only locked OMNI2 files."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timedelta
import hashlib
from io import BytesIO
import json
from pathlib import Path
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

import numpy as np

HERE = Path(__file__).resolve().parent
LOCK = "df07e9446e62fad61617004a2942e798a4b71003700963a4b3ab7698389e7d73"
PLAN = "4162deee75f71387d5485466564b8fd9427c9eda51466bbeec6503779ca67890"
ERAS = ("historical","recent")
START = datetime(1970,1,1)
H = timedelta(hours=1)


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def digest(path):
    return sha(path.read_bytes())


def design():
    require(digest(HERE/"protocol.md")==PLAN and digest(HERE/"lock.json")==LOCK, "Changed design")
    return json.loads((HERE/"lock.json").read_bytes())


def records(file):
    with file.open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f,strict=True))


def table(file,rows):
    with file.open("x",encoding="utf8",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def save(file,doc):
    with file.open("x",encoding="utf8",newline="\n") as f:
        json.dump(doc,f,indent=2,allow_nan=False)
        f.write("\n")


def hour(y,m=1,d=1):
    return (datetime(int(y),m,d)-START)//H


def stamp(t):
    return (START+int(t)*H).strftime("%Y-%m-%dT%H:%M:%SZ")


def schedule(era):
    a,b = design()["settings"][era]
    return np.arange(hour(a),hour(b,12,31),3)


def register(out):
    out.mkdir(parents=True,exist_ok=False)
    files = {}
    for era in ERAS:
        clocks = schedule(era)
        path = out/(era+"-calendar.csv")
        table(path,[dict(issue_utc=stamp(t),target_utc=stamp(t+24)) for t in clocks])
        files[path.name] = digest(path)
        print(era,len(clocks),stamp(clocks[0]),stamp(clocks[-1]))
    save(out/"calendars.json",dict(lock=LOCK,protocol=PLAN,files=files))


def acquire(cache):
    years = design()["years"]
    cache.mkdir(exist_ok=True,parents=True)
    def get(y):
        name = f"omni2_{y}.dat"
        dest = cache/name
        locked = years[y]
        if dest.exists():
            require(digest(dest)==locked["sha256"],"Stale local file "+name)
            return
        for attempt in range(4):
            host = ("spdf","cdaweb")[attempt%2]
            url = f"https://{host}.gsfc.nasa.gov/pub/data/omni/low_res_omni/{name}"
            try:
                with urlopen(Request(url,headers={"User-Agent":"SpaceWx-Bench/temporal",
                             "Accept-Encoding":"identity"}),timeout=60) as reply:
                    require(reply.url==url and reply.status==200,"Unexpected response "+name)
                    raw = reply.read(locked["size"]+1)
                require(sha(raw)==locked["sha256"],"Revised archive "+name)
                with dest.open("xb") as f:
                    f.write(raw)
                return
            except (URLError,TimeoutError,ConnectionError):
                if attempt==3:
                    raise
                time.sleep(2**attempt)
    with ThreadPoolExecutor(max_workers=3) as p:
        list(p.map(get,[str(y) for y in range(1985,2010)]))
    print("25 historical OMNI2 inputs verified")


def load(cache,era):
    cfg = design()
    a,b = cfg["settings"][era]
    first = 1985 if era=="historical" else 2011
    columns = [0,1,2]+cfg["feature_columns"]
    arrays = []
    for y in range(first,b+1):
        raw = (cache/f"omni2_{y}.dat").read_bytes()
        require(sha(raw)==cfg["years"][str(y)]["sha256"],"Revised archive "+str(y))
        x = np.loadtxt(BytesIO(raw),usecols=columns)
        tt = np.arange(hour(y+1)-hour(y))
        require(len(x)==len(tt) and np.all(x[:,0]==y) and np.array_equal(x[:,1],1+tt//24)
                and np.array_equal(x[:,2],tt%24), "OMNI2 index "+str(y))
        v = x[:,3:].copy()
        v[np.isclose(v,cfg["fill_codes"],atol=.001)] = np.nan
        require(not np.isinf(v).any(),"Infinite measurement")
        arrays.append(v)
    return hour(first),np.vstack(arrays)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("step",choices=["fetch","calendars"])
    p.add_argument("directory",type=Path)
    args = p.parse_args()
    (acquire if args.step=="fetch" else register)(args.directory)
