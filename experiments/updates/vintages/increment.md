# What did this cycle add at the same deadline?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

This diagnostic follows inspection of the D4 and D5 scores, the one-minute clock reversal, event counts and version comparisons. It is exploratory. We reuse only locked files with the 13 December 2026 15:09:54 UTC source cutoff. We expect the clock to matter because previous issues can be late. This calculation does not change any original comparison, training case, verifying value or source assignment.

## Four values for the same target

Take each edge from earlier slot i to later slot j in (0,1), (1,2), (2,3), (0,3). Each deadline is the nominal slot time plus the same grace. Retain the one-copy rule already fixed for the public submission interface. For every prefix, take the highest eligible slot. In the absence of any eligible slot use Kp 2 or probability 0.05. Fix four decisions before reading verifying values.

* A is the original service using slots through i by the earlier deadline.
* B uses slots through i by the later deadline. This admits any late arrivals but withholds all intervening and new slots.
* C keeps the earlier choice A unless one of the slots after i through j is eligible by the later deadline. This admits the new slots without late arrivals from the earlier group.
* D is the ordinary later service using all slots through j by its deadline.

The increment at the **same deadline** is loss(D) minus loss(B). For the final adjacent pair this asks what access to the last bulletin adds, conditional on having all older reports already posted for this target. Compare it with the total chronological change loss(D) minus loss(A) and report the late contribution loss(B) minus loss(A). Also give the reverse order loss(C) minus loss(A) and loss(D) minus loss(C). Where an older late arrival and a new issue coincide, these orders need not agree. This is an accounting choice. There is no unique causal attribution of the difference.

## Fixed comparisons

Use all scheduled 2023–25 and 2026 January–September targets separately. Reconstruct all six public clocks, NCEI printed only and printed plus modification time at five minutes, and the first IEM copy with both times at 0, 1, 5 and 60 minutes. The focal diagnostic is D4, final adjacent pair, 2026, IEM at the scheduled minute and after one minute, already known to differ in total. Include D5 on the same schedules. Primary outcomes are the previous three-hour Kp MAE and flare-day Brier score. For each of the five differences above retain the whole schedule. Count changes of source, changes of value, improved, neutral and worse cases, and changes of hits and false alarms at Kp 5 or probability 0.10. Average over physical targets. Keep clock alternatives and both orderings regardless of result.

Use the previous 10,000 paired 28-day block draws by target year. Use complete target days with their original multiplicities and retain the short final block. Keep 95% pointwise percentile intervals and block deletion ranges whenever at least two blocks contain a numerical forecast change. Otherwise leave them empty. These comparisons are dependent, conditional on the archived copies and descriptive. Require the original scores to agree on the chronological contrast. Independently recover all four forecasts from the version database, check the forecast-only seal and recompute the estimates and their uncertainty. Include artificial clocks with and without simultaneous arrivals and check invariance to reports posted after the later deadline.
