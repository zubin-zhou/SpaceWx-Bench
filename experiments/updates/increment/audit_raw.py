"""Optional independent D6 field audit using the already pinned provider bytes."""
from argparse import ArgumentParser
from collections import Counter
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from hashlib import sha256
from pathlib import Path
import re
from zipfile import ZipFile

from locked import HERE, load, locked, must, read, save, sha, verify, write

ARCHIVE = "93eebdd431e274ad2b6f9076dfae02cf93cb8f4565ab16a3775c75e858aa4106"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def dt(y,m,d):
    return date(int(y), MONTHS.index(m)+1, int(d))


def issued(s):
    m, = re.findall(r"(?m)^:Issued:\s+(\d{4}) +(\w{3}) +(\d+) +(\d\d)(\d\d) UTC",s)
    return f"{dt(*m[:3])}T{m[3]}:{m[4]}:00Z"


def modified(meta):
    return parsedate_to_datetime(meta["modified"]).strftime("%Y-%m-%dT%H:%M:%SZ")


def triplets(data):
    selected = {}
    for d in read(locked(data,"documents.csv")):
        if d["kind"]=="RSGA" or (d["kind"]=="DAYPRE" and d["archive_utc"][:4] >= "2023"):
            selected[d["doc"]] = d
    rows = {}
    for r in read(locked(data,"values.csv")):
        if r["doc"] in selected:
            k = (r["doc"],int(r["position"]))
            must(k not in rows,"Repeated field")
            rows[k] = (r["date"], int(r["flux"]) if r["flux"] else None)
    return selected, rows


def verification(archive, cache, data):
    truth = {x["date"]:x for x in read(locked(data,"daily.csv"))
             if x["date"] >= "2023-01-01" and x["primary"] == "1"}
    dates = set()
    for file in sorted({r["source"] for r in truth.values()}):
        meta = archive[file]
        src = verify(cache/file,meta["sha256"]).read_text("ascii")
        (h,m,d,b,y), = re.findall(r"(?m)^:Issued:\s+(\d\d)(\d\d) UT +(\d+) +(\w+) +(\d{4})",src)
        when = f"{dt(y,b,d)}T{h}:{m}:59Z"
        for line in src.splitlines():
            if not line[:4].isdigit():
                continue
            yr,mo,day,value = map(int,line.split()[:4])
            key = str(date(yr,mo,day))
            r = truth[key]
            must(key not in dates and int(r["flux"]) == value and r["source"] == file,"DSD label")
            must(when == r["issue_upper_utc"] and modified(meta) == r["modified_utc"]
                 and r["eligible_utc"] == max(when,modified(meta)), "DSD version")
            dates.add(key)
    must(len(dates)==len(truth)==1369, "Verification dates")
    return truth


def audit(args):
    archive = load(verify(args.radio/"archive.json",ARCHIVE))
    data = args.radio/"data"
    source, cells = triplets(data)
    measured = {r["doc"]:r for r in read(locked(data,"report.csv"))}
    by_copy = {(d["filename"],d["sha256"]):key for key,d in source.items()}
    used, checked = set(), set()

    def confirm(name, payload):
        key = by_copy[name,sha256(payload).hexdigest()]
        rec = source[key]
        s = payload.decode("ascii")
        must(issued(s)==rec["issued_utc"], "Print clock "+name)
        used.add(key)
        return key,rec,s

    def fields(key,values,origin):
        for j, value in enumerate(values, 1):
            t = str(origin+timedelta(days=j))
            k = key,j
            if t > "2026-09-30":
                must(k not in cells, "Outside archive")
                continue
            expect = None if value == "NA" else int(value)
            must(cells[k] == (t,expect), "Printed field "+key)
            checked.add(k)

    # Date-conflicted copies are deliberately ineligible. Check their exclusion.
    rsga = {}
    with ZipFile(args.rsga) as z:
        for member in z.infolist():
            name = Path(member.filename).name
            if not name.endswith("RSGA.txt"):
                continue
            key,d,s = confirm(name,z.read(member))
            meta = archive[name]
            must(meta["sha256"] == d["sha256"] and modified(meta)==d["archive_utc"],"NCEI")
            obs = measured[key]
            if d["status"] == "date_conflict":
                must(obs["status"] == "date_conflict" and d["origin"] in
                     ("2025-12-03","2026-03-07"),"Unexpected conflict")
                continue
            body = s.split("Penticton 10.7 cm Flux",1)[1].strip().splitlines()
            first = body[0].split()
            origin = date.fromisoformat(d["origin"])
            must(first[:3] == ["Observed",f"{origin.day:02d}",MONTHS[origin.month-1]],"Report date")
            reading = "" if first[3] == "NA" else str(int(first[3]))
            must(obs["date"] == str(origin) and obs["flux"] == reading, "Current observation")
            line = body[1].replace(" ","")
            def daynum(o):
                return f"{o.day:02d}"+MONTHS[o.month-1]
            prefix = "Predicted"+daynum(origin+timedelta(days=1))+"-"+daynum(origin+timedelta(days=3))
            must(line.startswith(prefix),"Report forecast date")
            values = line[len(prefix):].split("/")
            must(len(values)==3,"Report horizon")
            fields(key,values,origin)
            rsga[key] = values

    for y in range(2023,2027):
        end = "09-29" if y==2026 else "12-31"
        filename = f"DAYPRE_{y}-01-01_{y}-{end}.zip"
        inventory = Counter()
        with ZipFile(args.daypre/filename) as z:
            for member in z.infolist():
                name = member.filename
                payload = z.read(member)
                key,d,s = confirm(name,payload)
                inventory[name,d["sha256"]] += 1
                sent = datetime.strptime(name,"DAYPRE_%Y%m%d%H%M.txt")
                must(("FXXX04 KWNP "+sent.strftime("%d%H%M")) in s and
                     d["archive_utc"]==sent.strftime("%Y-%m-%dT%H:%M:%SZ"), "IEM clock")
                clean = s.replace("_","")
                seq, = re.findall(r"(?m)^:Predictiondates:(.*)$",clean)
                targets = re.findall(r"(\d{4}) +(\w{3}) +(\d+)",seq)
                origin = date.fromisoformat(d["origin"])
                must([dt(*parts) for parts in targets]==[origin+timedelta(days=j) for j in (1,2,3)],
                     "DAYPRE target dates")
                values, = re.findall(r"(?m)^:10cmflux:\s+(\d+)\s+(\d+)\s+(\d+)\s*$",clean)
                fields(key,values,origin)
        must(inventory==Counter(map(tuple,archive[filename]["members"])),"IEM member multiplicity")
    expected = {k for k in cells if source[k[0]]["status"] != "date_conflict"}
    must(checked==expected and used==source.keys(), "Raw coverage")

    truth = verification(archive,args.dsd,data)
    conflict = []
    daypre = {}
    for k,r in source.items():
        if r["kind"]=="DAYPRE":
            daypre.setdefault((r["origin"],r["issued_utc"]), []).append(k)
    for key, values in rsga.items():
        rec = source[key]
        orig = rec["origin"]
        if orig < "2023-01-01" or measured[key]["status"]!="ready":
            continue
        for pair in daypre.get((orig,rec["issued_utc"]), []):
            for pos in (1,2,3):
                if (key,pos) not in cells:
                    continue
                t,first = cells[key,pos]
                other,second = cells[pair,pos]
                must(t==other,"Same-issue target")
                if first != second:
                    cut = orig+"T23:00:00Z"
                    conflict.append(dict(date=orig,target=t,position=pos,issue=rec["issued_utc"],
                                         rsga=first,daypre=second,dsd=int(truth[t]["flux"]),
                                         eligible=int(max(rec["eligible_utc"],source[pair]["eligible_utc"])<=cut),
                                         report_sha=rec["sha256"],daypre_sha=source[pair]["sha256"]))
    details = dict(reports=len(measured),status=dict(Counter(r["status"] for r in measured.values())),
                   daypre=len(used)-len(measured),daypre_prints=len(daypre),checked_forecast_fields=len(checked),
                   excluded_conflict_fields=len(cells)-len(checked),dsd=len(truth),archive=ARCHIVE,
                   disagreements=len(conflict),code=sha(Path(__file__)))
    args.out.mkdir(exist_ok=False,parents=True)
    save(args.out/"raw.json",details)
    write(args.out/"conflicts.csv",sorted(conflict,key=lambda r:(r["date"],r["position"])))
    print(details)


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    for s in ("rsga","daypre","dsd","out"):
        p.add_argument(s,type=Path)
    p.add_argument("--radio",type=Path,default=HERE.parent/"radio")
    audit(p.parse_args())
