# Research commands

Run these from the repository root. For your first model, use [Quickstart](../../examples/quickstart/README.md). For paper results, use [Frozen](../../docs/FROZEN.md).

| Previous checkout path | Current checkout path | Purpose |
|---|---|---|
| `start.py` | [analysis/tools/adapter.py](adapter.py) | Run a custom adapter across tasks |
| `benchmark.py` | [analysis/tools/benchmark.py](benchmark.py) | Inspect calendars and run supporting studies |
| `frozen.py` | [analysis/tools/frozen.py](frozen.py) | Internal reader for the verified Frozen kit |

```sh
python analysis/tools/benchmark.py catalog
python analysis/tools/adapter.py --help
```

The standalone ZIPs and pinned paper revision keep their original commands. In particular, run `python start.py` inside the extracted Quickstart folder. For the current checkout use `python wxbench.py coverage` or [follow the walkthrough](../../docs/START-HERE.md).

[Verification](../../docs/RELEASE.md) · [Study index](../../experiments/README.md) · [Data access](../../docs/ACCESS.md)
