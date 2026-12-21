"""Create a self-contained, network-free viewer from the score replay."""

import base64
import hashlib
import json
import re
import zipfile

from wxio import HERE, PAIRS, PANELS, check, data_rows


def render(folder, dest):
    def read(k):
        return data_rows((folder / (k + ".csv")).read_bytes())

    results = {(r["panel"], r["pair"]): r for r in read("linked") if r["screen"] == "base"}
    years = read("years")
    panels = {}
    codes = {"separated": 0, "tie": 1, "nonpositive": 2}
    with zipfile.ZipFile(folder / "curves.zip") as z:
        for p in PANELS:
            panels[p] = {}
            for pair in PAIRS:
                info = results[p, pair]
                cases = data_rows(z.read(f"{p}/{pair}/complete.csv"))
                curves = [
                    [int(r[k + "_gain2"]) for r in cases] for k in ["file", "month", "month_x"]
                ]
                annual = {
                    row["year"]: codes[row["result"]]
                    for row in years
                    if row["pair"] == pair and row["panel"] == p and row["partial"] == "0"
                }
                panels[p][pair] = dict(
                    y=curves, years=annual, month=int(info["month"]), linked=int(info["file"])
                )
    products = {
        row["screen"]: row
        for row in read("products")
        if row["variant"] == "both"
        and row["pair"] == "direction"
        and row["step"] == "0"
        and row["scope"] == "calendar"
    }
    for row in read("editions"):
        if row["pair"] == "direction" and row["scope"] == "calendar":
            for key in ["first", "last"] if row["screen"] == "last" else [row["screen"]]:
                products[key].update(
                    {field: row[field] for field in ["lowest", "highest", "multiple"]}
                )
    proof = json.loads((folder / "witness.json").read_bytes())
    model = dict(
        panels=panels,
        products=products,
        witness=proof["original_messages"] + [proof["first"], proof["second"]],
    )
    encoded = json.dumps(model, separators=(",", ":"))
    check("<" not in encoded, "HTML data")
    doc = (HERE / "viewer.html.in").read_text(encoding="utf8").replace("@DATA@", encoded)
    for tag, key in [("style", "@CSS@"), ("script", "@JS@")]:
        payload = re.search("<" + tag + ">(.*?)</" + tag + ">", doc, re.S)[1]
        doc = doc.replace(key, base64.b64encode(hashlib.sha256(payload.encode()).digest()).decode())
    with dest.open("xb") as f:
        f.write(doc.encode())
