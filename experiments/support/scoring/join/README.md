# What if the report key is lost?

[Plan](PLAN.md) · Parent guide · [Terms](../RIGHTS.md)

Keep one of the three lead scores attached to each named bulletin. The other two stay together and retain their month. Lose only the key that links the pair to a particular bulletin. If the total gain on each day remains known, two pairs with the same sum in a month can trade places. The original matched predictions and outcomes stay together inside every loss entry. Re-linking makes no claim about other physically possible solar histories.

We used 17,863 complete reports and assumed return by the next decision. Turn up one of the two free leads while splitting the rest equally. In each interchangeable group, sort the free lead in the same order as the fixed lead for the lowest attainable worst gain. Reverse for the highest. Exchanging an inverted pair of rows increases the larger weighted sum weakly and preserves the total. Hence it cannot decrease the sum of the largest k positive contributions. Appendix B gives the details.

| Daily fields retained in addition to the month and one fixed lead | Ambiguous first erasure counts | Maximum width in reports | Ambiguous sign decisions at the six stated rates |
| --- | ---: | ---: | ---: |
| Gain | 42 / 60 | 8 | 0 / 360 |
| Both absolute error sums | 6 / 60 | 1 | 0 / 360 |
| Both sums and current reading | 0 / 60 | 0 | 0 / 360 |

Each denominator of 60 is five periods × three fixed leads × two movable leads × two illustrative ratios. The 360 sign decisions rotate the same priorities over six rates. They overlap. The finer check uses all integer budgets. Adding the reading resolves the erasure counts in this test, even though 48 of the 60 numerical curves can still vary. These results apply only to this specific loss of links.

In the recent US archive with 98 losses and 69 h fixed, the first tie along the 21 h path can be as low as 802/1091 or as high as 892/1179. Retaining both error sums narrows the bounds to 840/1121 and 868/1157. Thus even with both sums, some admissible assignments lose the guarantee by a 75% share and others still pass. Keeping the reading fixes the boundary at 868/1157.

## Recompute the endpoints

From the extracted article kit, with the three numerical packages in `kits`, run these commands. No external dependencies are required.

```sh
python -IBS join/rejoin.py kits/studies/SpaceWx-Bench-Horizons.zip new-links
python -IBS join/attest.py kits/studies/SpaceWx-Bench-Horizons.zip new-links new-check.json
```

Compare the first output to `join/expected.json` and the second to `join/attested.json`. The two scripts read the original score inputs separately. The checker validates each bijection and its ordering, uses integer histograms for the minima and certifies zero at every finite tie. It also exhausts small synthetic cases. `results.zip` contains the following CSVs.

* `moves.csv` identifies each changed pair assignment. All slots missing from a given key's table keep their original partners. `lower` and `upper` refer to remaining gain.
* `ranges.csv` gives all first erasure counts, widths and largest vertical differences over all integer budgets. The integer values share the stated denominator.
* `grid.csv` gives exact weighted results at 0, 1, 5, 10, 25 and 100 percent, rounded down to whole reports.
* `bounds.csv` gives the first tie share along the indicated path. `initial` means equal weights already fail and `never` means the path cannot fail.

The scripts also keep the trivial cases where the emphasized and fixed leads coincide or the ratio is one. The plan follows the weight analysis and predates the relinking calculations. Preserve [source credits](../CREDIT.txt) with derivative work.
