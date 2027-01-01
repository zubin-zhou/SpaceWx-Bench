# Evaluate a warning service

> **Legacy IDs.** For the new paper task order, use the [physical API and CLI](PHYSICAL.md). Examples below keep their original numbering.

Use the GitHub checkout with Python 3.11 and NumPy 2.2.6 on CPU. From the repository root, choose a fresh output folder. No download or model training infrastructure is required for the example.

```sh
python -m spacewx warning both --out demo_warnings
```

Read **warnings.csv** first. Each row compares your entry with the registered reference on the intact archive in one test window. In the example both storm models catch 23 of 64 storms in 2025. Six gained and six lost means only 17 were shared. False alarms cost 642 hours for the entry and 786 for the reference. Equal validation budgets can produce different test costs.

- R1 compares with linear on the joint-5 storm protocol. The two forecast leads share a validation budget. A continuous Kp >= 5 event counts once if a forecast hits any active interval at least 12 hours before onset. False alarms count distinct quiet target hours (three per interval).
- R3 compares with latest using entrant-matched fits. Calibrate on quiet validation days at 5%. Any of three updates above threshold triggers a daily alert. False alarms count quiet UTC days.
- Both runs the two services independently. Never sum hours and days. These are the checkout entrant protocols. Use [Frozen](FROZEN.md) for paper-specific Proxy comparisons.

Open R1/report/events.csv or R3/report/events.csv. Each row identifies an observed storm onset or X1+ flare day. entry_h and reference_h are first qualifying notice in hours. Blank means no qualifying hit. Flare notice runs to UTC day start, not the flare instant. For outage comparisons see scores.csv (positive favors entry), report/pairs.csv and report/witnesses.json under each service. The registered search removes up to 5% of files in at most two runs per window.

## Bring a model

Copy [examples/example.py](../examples/example.py) outside the checkout. Implement only fit(service, train, validation) for the requested services. Use trusted Python files only. The forecast-only candidates hook is separate.

```sh
python -m spacewx warning R1 --model my_model.py --out storms
python -m spacewx warning R3 --model my_model.py --out flares
```

Or use Python from the checkout.

```python
from spacewx.warning import run_warning
summary = run_warning("both", "my_run", model="my_model.py")
```

Fit once per service and return a callable taking one query dictionary and returning one finite probability in [0,1]. Parse CSV strings and handle missing values. Use training labels to fit, validation to choose, and keep the predictor fixed across eligible replacement bulletins. The scorer handles unavailable files and fallback. Inspect data/train.csv, validation.csv and queries.csv under each service for the schema. R1 includes native, bulletin_kp and lead_h. R3 includes cycle and value_0 through value_3. Test predictions for one bulletin per call cannot represent replacements.

To check a default run, execute `python examples/check_warning.py demo_warnings`. For failures inspect R1.log or R3.log in the output folder.
