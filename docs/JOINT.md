# Which bulletin should two services recover?

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

Run from the GitHub checkout with Python 3.11 and NumPy 2.2.6. The default CPU example removes three consecutive editions starting 6 November 2025 at 00:30 UTC. Use a new directory each time.

```sh
python -m spacewx joint --out first
```

Open **first/joint.csv**. The first two rows are the intact archive and the shared outage. Each subsequent row restores just the named UTC edition to both services with all other missing editions still absent. The default models are the registered R1 linear and R3 latest references. These checkout protocols differ from the paper's frozen Proxy case study.

## Replace either or both services

Use [trusted warning adapters](WARNING-API.md), or point to previous warning output roots to reuse predictions without refitting.

```sh
python -m spacewx joint --storm my_storm.py --out one
python -m spacewx joint --storm my_storm.py --flare my_flare.py --out two
python -m spacewx warning both --out demo
python -m spacewx joint --storm demo --flare demo --out shared
python examples/check_joint.py demo
```

For a custom calendar use --year 2025 or 2026 and --missing followed by space-separated UTC stamps (YYYYMMDDhhmm). The same options work in Python.

```python
from spacewx.joint import run_joint

run_joint("stress", storm="demo", flare="demo", year=2025, missing=[
    "202506110030", "202506111230", "202506120030", "202506121230",
    "202506130030", "202511070030", "202511071230", "202511080030",
])
```

This illustrative stress test combines two selected runs. The example adapters lose two storm warnings and two flare days. Restoring June 12 at 00:30 recovers both storm warnings. Restoring November 8 at 00:30 recovers both flare days. These are selected scenarios, not outage frequency estimates.

## Interpret results

- calendar.csv maps timestamps to common filenames. Index positions can differ between services. The initial outage must fit 5% of files and two runs per service. Restoring an interior edition can split a run.
- scenario.json records the year, requested stamps, calendar identities and prediction hashes for custom entries. Thresholds use the original validation rules and stay fixed across outages.
- joint.csv counts losses and gains relative to intact. Recovered counts originally lost events that return. Keep false hours (R1) separate from false days (R3).
- Among single-edition repairs, preferred means no other repair improves hits or reduces false alarms without worsening the other quantity. shared_choice marks repairs preferred by both. Ties count. This does not require either service to gain a hit. Check recovered and costs before deciding whether to repair.
- events.csv identifies each observed storm onset or flare day. Compare notice_h against intact_h in hours. Blank means no qualifying hit. Storms require 12 hours of notice. Flare notice is measured to UTC day start.

