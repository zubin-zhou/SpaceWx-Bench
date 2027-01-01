# Supporting files

[Start here](../../docs/START.md) · [Paper and archive checks](../../docs/REPRODUCE.md) · [Training examples](examples/README.md) · [Notebooks](examples/notebooks/README.md)

| Folder | Role |
|---|---|
| benchmark | Forecast calendars and scoring protocols |
| companions | Auxiliary inputs and comparison tables |
| examples | Training, notebooks and starter checks |
| reproduce | Data preparation and paper verification |
| scoring | Decision rules and participant scoring |
| weights | Frozen model parameters |

Use the [portable workspace](../../docs/REPRODUCE.md#portable-workspace) for auxiliary scripts with root-relative paths. The offline export uses layout.json to restore the files required by the original checksum manifests. The installation backend stages only package inputs in a temporary directory.

## Historical checkout

Use `python replay.py` from a full checkout with Python 3.11 to verify the current file list. Use `python replay.py prepare NEW_DIR` to recover the study tree or `python replay.py export NEW_DIR` for its portable layout. Both require a new directory.

`checkout.json` records path moves and reverse edits from the public files to the study inputs pinned at 0bcb777. The portable step also restores the original access guide and runner against the digests in layout.json. Keep these historical hashes fixed. When changing a mapped file, refresh the reverse edits and test both layouts before publication.
