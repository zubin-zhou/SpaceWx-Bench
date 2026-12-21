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
