"""Indexed views on the original scientific splits. No implicit network access."""

import csv
import hashlib
import io
import json
import zipfile
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from .core import ROOT, SCALAR, check, load_dataset
from .development import Partition

IMAGE_SHA = "48ea6543309c8e963cf832447e4b901f1e1f810fa9ae00878fb8f4497fffe065"
FRAME_SHA = "67cb88c9ef9def12ed300897e732a10c91213eddd0f8774e348a2b7d992381f8"


def _time(s):
    return datetime.fromisoformat(str(s).rstrip("Z"))


def _assets(path):
    path = Path(path) if path else ROOT / "kits/SpaceWx-Bench-Images.zip"
    if path.is_dir():

        def read(n):
            return (path / n).read_bytes()

        raw, frames = read("suvi.npz"), read("frames.jsonl")
    else:
        with zipfile.ZipFile(path) as outer:
            inner = outer.read("SpaceWx-Bench-Images/SpaceWx-Images.zip")
        with zipfile.ZipFile(io.BytesIO(inner)) as kit:
            raw, frames = [
                kit.read("SpaceWx-Images/assets/" + n)
                for n in ("suvi.npz", "frames.jsonl")
            ]
    for b, h in [(raw, IMAGE_SHA), (frames, FRAME_SHA)]:
        check(hashlib.sha256(b).hexdigest() == h, "Changed SUVI asset")
    with np.load(io.BytesIO(raw), allow_pickle=False) as f:
        keys = list(zip(f["task"], f["split"], f["issue"], strict=True))
        images = f["images"]
        check(
            f["bands"].tolist() == [195, 94, 131] and images.shape == (3260, 3, 32, 32),
            "SUVI layout",
        )
    records = list(map(json.loads, frames.splitlines()))
    lookup = {}
    for j, (key, r) in enumerate(zip(keys, records, strict=True)):
        check(
            key not in lookup
            and j == r["index"]
            and key == (r["task"], r["split"], r["issue_utc"]),
            "SUVI keys",
        )
        issue = _time(key[2])
        last = max(
            _time(x[k]) for x in r["frames"] for k in ("end", "modified", "created")
        )
        first = min(_time(x["end"]) for x in r["frames"])
        check(
            last + timedelta(minutes=15) < issue < first + timedelta(days=1),
            "SUVI time gate",
        )
        lookup[key] = j
    return images, records, lookup


@dataclass(frozen=True)
class IndexedPartition(Partition):
    sample_id: np.ndarray
    task: str
    fold: str
    split: str
    suvi_index: object
    _assets: object

    @property
    def suvi_mask(self):
        return None if self.suvi_index is None else self.suvi_index >= 0

    def __getitem__(self, i):
        item = super().__getitem__(i)
        item["sample_id"] = str(self.sample_id[i])
        if self._assets is not None:
            j = self.suvi_index[i]
            item["suvi_mask"] = bool(j >= 0)
            item["suvi"] = (
                self._assets[0][j].copy()
                if j >= 0
                else np.zeros((3, 32, 32), np.float32)
            )
        return item

    def index_rows(self):
        """One row per decision. A negative image index must never index a tile."""
        for i, sid in enumerate(self.sample_id):
            issue, target, group = map(
                str, (self.issue[i], self.target[i], self.group[i])
            )
            clock, cycle = group.split("/") if self.task in ("D4", "D5") else ("", "")
            row = {
                "task": self.task,
                "fold": self.fold,
                "split": self.split,
                "row_index": i,
                "sample_id": str(sid),
                "issue_utc": issue,
                "target_utc": target,
                "lead_h": (_time(target) - _time(issue)).total_seconds() / 3600,
                "group": group,
                "clock": clock,
                "cycle": cycle,
                "base_mask": "".join(map(str, np.isfinite(self.x[i]).astype(int))),
                "weight": "" if self.weight is None else float(self.weight[i]),
            }
            if self._assets is not None:
                j = int(self.suvi_index[i])
                row.update(
                    suvi_index=j,
                    suvi_mask=j >= 0,
                    reason=(
                        "available"
                        if j >= 0
                        else "outside_protocol"
                        if j == -2
                        else "no_eligible_tile"
                    ),
                )
            yield row

    def image_frames(self, i):
        """Return source keys, band, timestamps and hashes, never raw frames."""
        import copy

        if self._assets is None or self.suvi_index[i] < 0:
            return ()
        return tuple(copy.deepcopy(self._assets[1][self.suvi_index[i]]["frames"]))

    @property
    def modality_columns(self):
        """Zero-based feature positions in the unmodified base matrix."""
        if self.task in SCALAR:
            return {"history": tuple(range(len(self.columns)))}
        if self.task in ("D4", "D5"):
            return {"bulletin": (0, 1, 2, 3), "schedule": (4, 5)}
        if self.task == "D6":
            return {
                "history": (0, 2),
                "bulletin": (1,),
                "reserve": (3,),
                "schedule": (4,),
            }
        return {"upstream_probability": (0,), "bulletin": (1,), "schedule": (2,)}

    def modality_rows(self):
        """Long index. Base columns reference the same row as the decision."""
        groups = self.modality_columns
        for i, sid in enumerate(self.sample_id):
            common = {
                "task": self.task,
                "fold": self.fold,
                "split": self.split,
                "sample_id": str(sid),
                "row_index": i,
                "issue_utc": str(self.issue[i]),
                "channel": "",
                "source_key": "",
                "source_sha256": "",
                "observation_end_utc": "",
                "archive_latest_utc": "",
                "tile_index": "",
                "time_basis": "decision_cutoff",
            }
            for name, cols in groups.items():
                mask = np.isfinite(self.x[i, list(cols)])
                yield dict(
                    common,
                    modality=name,
                    columns="|".join(self.columns[k] for k in cols),
                    mask="".join("1" if ok else "0" for ok in mask),
                )
            if self.suvi_index is None:
                continue
            frames = self.image_frames(i)
            if not frames:
                yield dict(
                    common,
                    modality="suvi",
                    columns="",
                    mask="0",
                    time_basis="unavailable",
                )
            for f in frames:
                latest = max(_time(f[k]) for k in ("end", "created", "modified"))
                yield dict(
                    common,
                    modality="suvi",
                    columns="",
                    mask="1",
                    channel=f["band"],
                    source_key=f["key"],
                    source_sha256=f["sha256"],
                    tile_index=int(self.suvi_index[i]),
                    observation_end_utc=_time(f["end"]).isoformat() + "Z",
                    archive_latest_utc=latest.isoformat() + "Z",
                    time_basis="archive_plus_15min",
                )

    def write_index(self, path, *, modalities=False):
        rows = self.modality_rows() if modalities else self.index_rows()
        first = next(rows)
        with Path(path).open("x", encoding="utf8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=first.keys())
            w.writeheader()
            w.writerow(first)
            w.writerows(rows)


def _part(p, task, fold, split, assets):
    direction = fold if task == "D3" else ""
    keys = [
        json.dumps([task, direction, str(t), str(u), str(g)], separators=(",", ":"))
        for t, u, g in zip(p.issue, p.target, p.group, strict=True)
    ]
    ids = np.array([hashlib.sha256(k.encode()).hexdigest() for k in keys])
    check(len(set(ids)) == len(p), "Duplicate decision")
    at = None
    if assets is not None:
        at = np.array(
            [
                assets[2].get((task, split, t), -1)
                if task == "D6" or g == "header/2"
                else -2
                for t, g in zip(p.issue, p.group, strict=True)
            ]
        )
    return IndexedPartition(
        **vars(p),
        sample_id=ids,
        task=task,
        fold=fold,
        split=split,
        suvi_index=at,
        _assets=assets,
    )


def iter_folds(
    task, *, calendar=None, modalities=("base",), assets=None, download=False
):
    """Yield complete folds in the original evaluation order."""
    check(not download, "No automatic downloads. See docs/ACCESS.md.")
    task = task.upper()
    if task == "KP":
        task = "D7"
    internal = "KP" if task == "D7" else task
    mods = {modalities} if isinstance(modalities, str) else set(modalities)
    check(mods in ({"base"}, {"base", "suvi"}), "Use base or base + suvi")
    check("suvi" not in mods or task in ("D5", "D6"), "SUVI is limited to D5 and D6")
    check(assets is None or "suvi" in mods, "Request suvi to use assets")
    ds = load_dataset(internal, calendar)
    images = _assets(assets) if "suvi" in mods else None
    for s in ds.splits():
        yield replace(
            s,
            task=task,
            **{
                name: _part(getattr(s, name), task, s.fold, name, images)
                for name in ("train", "val", "test")
            },
        )


def open_task(
    task, *, fold=None, calendar=None, modalities=("base",), assets=None, download=False
):
    """Return exactly one fold. Use iter_folds for annual or directional tasks."""
    if task.upper() in SCALAR and fold is None:
        raise ValueError("Specify fold or use iter_folds for all years or directions")
    for s in iter_folds(
        task, calendar=calendar, modalities=modalities, assets=assets, download=download
    ):
        if fold is None or str(fold) == s.fold:
            return s
    raise ValueError("Unknown fold for " + task)
