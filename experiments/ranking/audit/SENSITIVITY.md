# Can the observed conflict be explained by label choice or by a few blocks?

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

Final diagnostic after inspecting the effect bounds, 15 December 2026. Keep the clocks, submitted predictions, 3,542-second cap and ten existing D6 comparisons. The first proof of the half-gap conflict uses just the three H leads. Equal weights already suffice. The sharper bounds use additional columns. This follow-up asks about the *simple sufficient certificate*, not a search over other weights or new models.

Let d be absolute error with the added forecast minus absolute error without, for each decision date and comparison. Nonparticipating ends and common fallbacks contribute zero. To confirm the same conflict it suffices that all 21 quantities below are positive. Compute as signed sums divided by 1,004, in sfu.

* Ten original advantages, each a sum of −d.
* Ten margins for separate reversals past half the corresponding original gap, each a sum of max(0,d) + d/2.
* One deficit in the best shared H reversal, a sum of −h/2 − max(0,h) with h the sum of d over the three H leads.

Run two diagnostic checks separately.

1. Exchange only the scoring values on the recorded DSD, RSGA and eligible first/last DAYIND menu, one value per target shared by every use. With 13 binary differences this is 8,192 distinct assignments. Recompute the original and adverse gaps together. Keep the same 1,004 dates per lead. Do not vary predictors, feedback or the missing editions.
2. With DSD, weight contributions by common decision-day blocks, preserving the shared file. Show deletion ranges and 95% simultaneous bands across the 21 margins separately for 28- and 56-day blocks, using the earlier year-stratified 10,000 multinomial draws with seed 151201, the 2023 stub fixed on resampling, absolute studentized maximum and the higher 95th percentile. Use a common positive normalization of 1,006 / 1,004 times the weighted mean across decision dates to preserve the equal-weight sum identity. Include every leave-one-block result including deleting the stub. Count reweightings with every margin positive and list any affected comparisons. No claim about the optimal schedule on a sample where this sufficient check fails. Repeated draws are not occurrence probabilities or unseen evidence.

Frozen verifier code SHA-256 31737979de818eae5ea072d4a8328cb065336008cb85db5848dfa76da94467ef, reference table 00f5f1bf5707d970071f19393e565cde10678e1c48d896c646cbc4f6e1b5b806. Earlier size table f7e0af872820e5aeb3cdf9c1fbc66abe5e4a0ac248fd0cc2118bbc0f39a5692a. Earlier separate check 869ea384b016f685bcd18691830a011a918b1fae21d9aafe3cdfbd50c064ae67. No pre-registration, new samples or new choice of threshold.
