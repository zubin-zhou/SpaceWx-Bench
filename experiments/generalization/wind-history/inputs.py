"""Wind-only temporal control. Register clocks before reading observations."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime,timedelta
from hashlib import sha256
import json
from pathlib import Path
import time
from urllib.request import Request,urlopen
from urllib.error import URLError
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
LOCK = "c99047767f122e2a0a7f27e59ea63fd6dc0346a5e0947a3026a8e03d29f012d8"
PLAN = "29fdbbe0c262231485f9d3b2f6989c98c08d77e40a21251a43141b6732e30ebb"
ERAS = ("historical","recent")
ZERO = datetime(1970,1,1)
H = timedelta(hours=1)


def check(ok,message):
    if not ok:
        raise ValueError(message)


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def stamp(t):
    return (ZERO+int(t)*H).isoformat()+"Z"


def hour(y,m=1,d=1):
    return (datetime(int(y),m,d)-ZERO)//H


def design():
    check(digest(HERE/"lock.json")==LOCK and digest(HERE/"protocol.md")==PLAN,"Wind design changed")
    return json.loads((HERE/"lock.json").read_bytes())


def table(path,rows):
    with path.open("x",encoding="utf8",newline="") as f:
        writer = csv.DictWriter(f,list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read(path):
    with path.open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f,strict=True))


def save(file,doc):
    with file.open("x",encoding="utf8",newline="\n") as f:
        json.dump(doc,f,indent=2,allow_nan=False)
        f.write("\n")


def clocks(start,end):
    return np.arange(hour(start),hour(end+1)-72,48)


def calendar(out):
    out.mkdir(exist_ok=False,parents=True)
    files = {}
    for key,(_,start,end) in zip(ERAS,design()["windows"]):
        path = out/(key+"-calendar.csv")
        t = clocks(start,end)
        table(path,[dict(issue_utc=stamp(k),target_utc=stamp(k+72)) for k in t])
        files[path.name] = digest(path)
        print(key,len(t),stamp(t[0]),stamp(t[-1]))
    save(out/"calendars.json",dict(protocol=PLAN,lock=LOCK,files=files))


def fetch(old):
    old.mkdir(parents=True,exist_ok=True)
    def get(item):
        filename = item["file"]
        path = old/filename
        if path.exists():
            check(digest(path)==item["sha256"],"Stale Wind input "+filename)
            return
        for trial in range(4):
            url = item["url"]
            if trial%2:
                url = url.replace("spdf.gsfc.nasa.gov","cdaweb.gsfc.nasa.gov")
            try:
                with urlopen(Request(url,headers={"User-Agent":"SpaceWx-Bench/wind-history",
                             "Accept-Encoding":"identity"}),timeout=50) as reply:
                    check(reply.status==200 and reply.url==url,"Unexpected response")
                    b = reply.read(item["size"]+1)
                check(sha256(b).hexdigest()==item["sha256"],"Unexpected Wind product "+filename)
                with path.open("xb") as f:
                    f.write(b)
                return
            except (URLError,TimeoutError,ConnectionError):
                if trial==3:
                    raise
                time.sleep(2**trial)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(get,design()["inputs"][:65]))
    print("Verified 65 earlier Wind archives")


def inventory(old,recent,manifest):
    cfg = design()
    check(digest(manifest)==cfg["manifest_sha256"],"Wrong Wind manifest")
    with ZipFile(manifest) as f:
        records = json.loads(f.read("wind_raw_file_manifest.json"))
    names = {r["path"]:r["sha256"] for r in records if r["path"].endswith((".asc",".txt"))
             and r["path"].startswith(("20","wind_merged_hr"))}
    check(len(names)==219,"Unexpected Wind coverage")
    for file,h in names.items():
        check(digest(recent/file)==h,file)
    for i,r in enumerate(cfg["inputs"]):
        check(digest((old if i<65 else recent)/r["file"])==r["sha256"],r["file"])


def series(folder,start,end):
    """Hourly fields, in order magnitude, speed, density and Bz."""
    first = hour(start)
    vals = np.full((hour(end+1)-first,4),np.nan)
    seen = set()
    rejected = 0
    n_plasma = 0
    for year in range(start,end+1):
        for month in range(1,13):
            name = f"{year}{month:02}_wind_mag_1hour.asc"
            for line in (folder/name).read_bytes().splitlines():
                f = line.split()
                check(len(f)==21,"MFI schema")
                try:
                    dt = datetime(*map(int,f[:5]))
                except ValueError:
                    rejected += 1
                    continue
                if dt.month!=month or dt.year!=year:
                    rejected += 1
                    continue
                u = (dt-ZERO)//H-first
                check(u not in seen,"Duplicate MFI clock")
                seen.add(u)
                mag,bz,count = map(float,(f[10],f[9],f[15]))
                if 0<count<1.e30:
                    if np.isfinite(mag) and mag>=0:
                        vals[u,0] = mag
                    if np.isfinite(bz) and not np.isclose(bz,-1e31):
                        vals[u,3] = bz
        plasma = (folder/f"wind_merged_hr{year}.txt").read_bytes().splitlines()
        check(len(plasma)==8760,"Different COHO year size")
        for j,line in enumerate(plasma):
            f = line.split()
            check(len(f)==18 and list(map(int,f[:3]))==[year,1+j//24,j%24],"Plasma clock")
            idx = hour(year)-first+j
            speed,density = float(f[10]),float(f[16])
            if np.isfinite(speed) and speed>0 and speed!=99999.9:
                vals[idx,1] = speed
            if np.isfinite(density) and density>0 and density!=999.99:
                vals[idx,2] = density
        n_plasma += len(plasma)
    qa = dict(archive_hours=len(vals),mfi_times=len(seen),rejected_mfi_clocks=rejected,
              coho_times=n_plasma,absent_coho_hours=len(vals)-n_plasma,
              valid_hours=np.isfinite(vals).sum(axis=0).tolist())
    return first,vals,qa


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("step",choices=["fetch","calendars"])
    p.add_argument("directory",type=Path)
    args = p.parse_args()
    (fetch if args.step=="fetch" else calendar)(args.directory)
