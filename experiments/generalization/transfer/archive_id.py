"""Match archive identity without treating ZIP timestamps as issue clocks."""

import hashlib
import io
import json
import zipfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sha(b):
    return hashlib.sha256(b).hexdigest()


def logical_id(name, blob):
    if name.startswith("iem/") and name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            if sum(m.file_size for m in z.infolist()) > 30000000:
                raise ValueError("large IEM package")
            items = sorted((m.filename, sha(z.read(m))) for m in z.infolist())
        return sha(json.dumps(items, separators=(",", ":")).encode("ascii"))
    if name == "pre/sidc_202609.csv":
        lines = blob.splitlines()
        return sha(b"\n".join(lines[:1] + sorted(lines[1:])))
    return sha(blob)


def match(base):
    spec = json.loads((HERE / "archives.json").read_bytes())
    canonical = json.loads((HERE / "canonical.json").read_bytes())
    report = Counter()
    if set(spec) != set(canonical):
        raise ValueError("source manifest")
    for k, record in spec.items():
        body = (base / k).read_bytes()
        if sha(body) == record["sha256"]:
            report["exact"] += 1
        elif logical_id(k, body) == canonical[k]:
            report["container_or_order_only"] += 1
        else:
            raise ValueError("Changed source, keep new version separate: " + k)
    return dict(report)
