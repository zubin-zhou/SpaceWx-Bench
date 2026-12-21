# Seven services, two observation regimes

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Both periods were studied before the new fits. We [locked the comparisons](PLAN.md) before training. Each period has 11,592 three-hour targets and 1,449 midnight decisions. The earlier period has 762 midnight wind windows with at least one missing reading and the later one 99. Coverage, solar conditions, labels and fitting histories vary together. These two samples cannot identify a coverage effect. All Brier numbers below are multiplied by 1,000. Smaller scores are better.

## Which stream should get priority?

D−W is the difference between updating Dst and updating solar wind. Positive favors wind. A star indicates that both 28- and 56-day simultaneous 95% bands exclude zero within the family of 14 event comparisons for that period.

| Service | 1993–96 entry | Presence | 2022–25 entry | Presence |
|---|---:|---:|---:|---:|
| Trees | −0.435 | −15.008* | +1.925* | −2.260 |
| Linear | +0.880 | −2.271 | +3.248* | +6.277* |
| Channel attention | −0.141 | −14.122* | +2.753* | −2.738 |
| GRU-D | +1.141* | −5.395 | +3.234* | +6.034 |
| Carry | +0.575 | −6.602 | +3.253* | +5.967 |
| TCN | +0.725 | −12.213* | +3.211* | +0.375 |
| iTransformer | +0.158 | −12.914* | +3.453* | +2.393 |

All seven favor wind for later entry, even if any single year is omitted. Only GRU-D separates on earlier entry. All seven favor Dst for earlier presence by point estimate, four under both block choices. Neither period establishes opposite preferences for the two events within any one service. This limits transfer of the earlier pooled example.

A choice between two streams differs from the value of adding one when the other is already available. For later presence, the D-only score is lower than W for just two services by point estimate. Yet adding Dst to W improves all seven, by 3.886 to 8.654. Both simultaneous bands exclude zero for all seven in the additional family of 140 update comparisons. The same seven differences are positive under both block choices in the earlier period. For later entry only the tree separates on this comparison. The TCN point difference is negative. All 14 O−W presence differences favor updating across both periods. For entry, only five later and no earlier O−W differences separate. The full tables retain both continuous tasks, all competing updates and individual seeds.

## Does a missing-data mechanism prevent loss?

With W, erase the newest six hours of all four wind channels at inference to obtain G. Keep every scheduled date and all earlier natural gaps. GRU-D and its no-decay control share initialization, masks, sampling and fitted task, with the decay factors as the only intervention in training. Network parameters are then learned separately. For each period compare the GRU-D G score and G−W penalty with each alternative for both events in one family of twelve.

- Earlier presence gives a useful warning. GRU-D improves the incomplete-input score over Carry by 1.524, yet its penalty difference is only −0.052 with intervals [−0.754, 0.649] and [−0.736, 0.631]. This comparison cannot establish protection from losing those hours. The incomplete-input score is the sole separated comparison in the early family.
- Later entry loss is 6.826 with GRU-D versus 7.520 with Carry. The difference is −0.694 with intervals [−1.070, −0.318] and [−0.992, −0.396]. Each paired seed gives a reduction (0.610, 0.296, 0.923). Dropping any year gives a reduction of 0.585 to 0.736. The G score difference is −0.733. The loss with GRU-D itself is clearly positive. For presence its penalty difference is +0.271 with both intervals spanning zero.
- TCN has a smaller later entry penalty (3.636), beating GRU-D by 3.190 with intervals [0.637, 5.743] and [0.869, 5.511]. The later G entry scores also favor TCN and iTransformer over GRU-D by 4.399 and 3.751. These and the two comparisons with Carry above are the five separated contrasts of twelve. In the additional continuous family, the later Kp penalty of GRU-D exceeds Carry's by 0.006 but is lower than TCN's and iTransformer's by 0.080 and 0.087. These are task- and service-specific effects.
- Missing a whole deadline switches to O. Flagging old disturbed Dst selects 225 and 191 midnight cases. For later entry, fallback under this rule costs less than the same expected annual counts under uniform delay for all seven, with separated differences for trees, attention, GRU-D, Carry and TCN. The old Bz rule (37 and 99 dates) separates only for later attention entry. No earlier excess cost or later presence excess separates. The earlier full-archive result for presence does not establish such an effect in each short period. An old disturbance and a new entry have different label histories. No result models actual outage frequency, real receipt or the value of causing a delay.

## Is the better updated service also the one that gained more?

Among 84 comparisons per period (21 pairs and four outcomes), W accuracy and own-backup gain have opposite point signs in 21 and 27. Both signs survive every one-year deletion in 5 and 15 of those. For instance, in 2022–25 TCN has a better W presence score than GRU-D (78.484 versus 81.720), but gains less over O (28.494 versus 30.043). For B, 20 and 33 pairs have opposite signs. **No reversal separates jointly** under either span for W, or under both spans for the descriptive B comparison. Each family covers 168 contrasts. With a shared backup the rankings coincide exactly. A weaker starting point can inflate apparent improvement. Do not attribute point reversals to architecture or claim a statistically established inversion.

## Independent checks and limitations

The new runs use one annual fit per service and seed shared across views, with 16,014 active parameters in GRU-D, 15,620 in Carry, 19,716 in TCN and 410,756 in iTransformer. The three archived references use different fitting protocols. The earlier W-only patch example lacks matched backups. Registered weights and raw labels were checked separately. All 96 reissues met the original neural tolerances. The second scoring path checked 10,304 block scores and 784 delay rows, including all earlier references. In the later W sample the iTransformer mean violates entry ≤ presence on 4,856 dates. Scores remain unprojected. An accuracy gain alone cannot certify probability consistency.

[Scores and violations](results/scores.csv) · [Paired bands and year deletions](results/bands.csv) · [Delay rules and uniform comparisons](results/delay.csv) · [All ranking pairs](results/pairs.csv) · [Commands and source limitations](README.md)
