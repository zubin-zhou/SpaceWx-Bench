# Reproduction utilities

Start with the [paper-to-command guide](../../../docs/REPRODUCE.md). Run commands at the repository root. Some helpers require source observations or generated intermediates. Select the relevant workflow before running individual files.

| Question | Entry points |
|---|---|
| Which data versions and claims are covered? | [Verification](VERIFY.md) · [Study inputs](STUDIES.md) |
| How do I recreate the dated samples? | [Calendar](CALENDAR.md) · [Update tasks](UPDATES.md) |
| How do I run outside the original environment? | [Portability](PORTABLE.md) · [Wheel locks](wheel_locks.py) |
| How are the paper examples checked? | [Appendix O](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/ranking/checks/README.md) · [Figure 1 and Appendix P](https://github.com/zubin-zhou/SpaceWx-Bench/blob/8fd7dfb3de9ffd535de977f1a3f15e397ed3aa68/experiments/warnings/pairs/README.md) |
| How do I verify model comparisons? | [Starter checks](../examples/tests/README.md) · [Full study index](../../README.md) |

Files named *-hashes.json bind a check to specific inputs. Keep paths and archive contents intact.
