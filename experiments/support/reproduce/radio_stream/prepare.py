"""Build the small chronological entry attachment. Requires no data files."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE=Path(__file__).resolve().parent


def build(out):
    parts={name:(HERE/name).read_bytes() for name in
           ("README.md","stream.py","predict.py","test_stream.py","prepare.py","reference.json")}
    for key,other,sig in [("submitted.py",HERE.parent/"radio_entry/submitted.py",
                          "e51efde861406d398c05708fdde30abb1e328cc16f7a1c3a75708492148f38ad"),
                         ("LICENSE",HERE.parent.parent/"LICENSE",
                          "ed990d506b6c21b8ba1392db9873733ec7cd9d1100645b3aa27b56bb84608fc6")]:
        data=(HERE/key if (HERE/key).is_file() else other).read_bytes()
        if sha256(data).hexdigest()!=sig:
            raise ValueError("Solver or license")
        parts[key]=data
    parts["SHA256SUMS"]="".join(sha256(v).hexdigest()+"  "+k+"\n"
                                   for k,v in sorted(parts.items())).encode("ascii")
    with ZipFile(out,"x") as z:
        for k,v in sorted(parts.items()):
            item=ZipInfo(k,(2026,12,15,0,0,0))
            item.create_system=3
            item.external_attr=0o100644<<16
            z.writestr(item,v,compress_type=ZIP_DEFLATED,compresslevel=9)
    print(len(parts),sha256(out.read_bytes()).hexdigest(),out.name)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    build(p.parse_args().out)
