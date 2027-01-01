# Train a new forecast on the benchmark splits

This example fits a model on each training fold and then calls it once per scheduled issue. It uses archived scalar histories, without the optional solar images. If your predictions already exist, go straight to the [CSV interface](../../reproduce/CALENDAR.md#submit-a-forecast).

## Run it

The [extended CPU replay](../../reproduce/VERIFY.md) creates `.replay/audit/folds` and `.replay/audit/fitted` including four prediction files, their scores and tests. For a shorter path, use a verified [primary calendar replay](../../reproduce/CALENDAR.md#rebuild-and-check) and its default observation cache, then run the following from the repository root with the same Python 3.11 environment.

```sh
python -B reproduce/prepare_folds.py --calendar .replay/calendar --out .replay/folds
python -B examples/fit/train.py --folds .replay/folds --out .replay/mine
python -B reproduce/run_calendar.py score --task dst-grid --run .replay/calendar --csv .replay/mine/dst-grid.csv --out .replay/my-dst.json
python -B reproduce/run_calendar.py score --task psp-to-solo-grid --run .replay/calendar --csv .replay/mine/psp-to-solo-grid.csv --partial --out .replay/my-solo.json
```

Use `--cache DIR` for a nondefault observation cache. In a completed extended run the calendar is `.replay/audit/calendar`, the cache is `.replay/audit/inputs` and no new export is needed. For a new model choose a new output directory. Add `--task dst-grid` to the training command to fit just that task. Use `--partial` for a submission with abstentions. The scorer records missed issues and supplies the selected fallback.

## Change the model

Replace `fit` in [train.py](train.py). This function receives one immutable `Train` object per fold and returns a function from an `Issue` to a finite number in physical units or `None` to abstain. The [loader](../../benchmark/folds.py) writes `issue_utc,target_utc,prediction`. It rejects NaN predictions. For example, this simple model fits a baseline and uses it when the latest value is missing.

```python
def fit(train):
    mean = float(train.weight @ train.y)

    def forecast(case):
        latest = case.x[-1, 0]
        return float(latest) if np.isfinite(latest) else mean

    return forecast
```

`train.x` has shape `(n,24,c)`. `case.x` has shape `(24,c)`. The rows are UTC hourly bins from `t−25` through `t−2`, oldest first, with NaN for unavailable inputs. `train.y` contains earlier targets at the task lead. Weights sum to one, uniform per row on D1 and D2 and uniform per source orbit then per row on D3. The training object includes source, issue times, group IDs, lead and cutoff. Each test call receives timestamps, a group and a fresh read-only input window. The callback has no test outcome field.

| Task | Channels in order | Training rows by fold | Scheduled | Example issued |
| --- | --- | ---: | ---: | ---: |
| `wind-field-grid` | Field magnitude, speed, density, GSM Bz | 1,428 / 1,579 / 1,734 / 1,824 | 692 | 692 |
| `dst-grid` | Dst, speed, density, GSM Bz, field magnitude | 73,606 / 81,653 / 89,553 | 8,760 | 8,760 |
| `psp-to-solo-grid` | Radial speed | 119 | 522 | 459 |
| `solo-to-psp-grid` | Radial speed | 84 | 818 | 356 |

Fields and Dst use nT, speeds km/s and number densities cm⁻³. D1 and D2 train on the registered complete historical rows. The cutoff is 5 December 00 UTC before each evaluation year (2023–26 for D1, 2023–25 for D2). D3 trains on the source spacecraft before 1 January 2023 and evaluates on the other spacecraft. Keep all test issues, including incomplete histories.

## What this verifies

The supplied examples reconstruct the D1 mean-filled Ridge, D2 Dst-only Ridge and D3 relaxed autoregression. [check.py](check.py) checks the inputs against a separate reconstruction, verifies all 10,792 decisions and compares the 10,267 predictions with the existing baselines. These predictions are a regression test of the loader. They do not add independent evidence for model skill.

Test outcomes are public. A later annual training fold can legitimately include earlier test dates. For D3 the opposite task also uses records from the other mission. Read files only through the intended fold, keep tasks separate and avoid fitting on future folds. The interface protects against accidental look-ahead inside the example. It cannot audit arbitrary user code. Keep the generated files local under [provider terms](../../../../SOURCES.md).
