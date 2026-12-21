# Verification and version notes

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

The two published branches share a code path and an offline replay. SHA-256 identities are checked before using inputs and after reconstruction. Local receipts are evidence of what was computed. They cannot attest when a historical user first received a product.

## Independent paths

- `clock_audit.py` uses a separate standard-library product index and reverse traversal to check all 27,843 Kp and 150,630 X selections against the archived projections. It checks Kp residuals in integer thirds, threshold confusion counts and all eight warning shifts. For X it constructs the attainable set of integer losses by dynamic programming and checks the minimal relabeling witnesses and shared lower and upper limits. Integer action differences verify 9,600 cost intervals. The audit is independent of the two scoring implementations but shares the curated source files.
- `raw_audit.py` parses Wind and spacecraft files directly, computes trajectory maxima separately and checks every eligible forecast and verification from the two physical panels. It solves the 48 Wind regressions by augmented least squares and the six orbit-weighted autoregressions by scalar covariance. The raw routine compares 8,304 nested and 3,656 hybrid predictions and 3,987 transfer targets. Neither the observations nor joined backup values are included in the public kit.
- `cohorts.py` rebuilds the 28,242 simulated action pairs and releases only sums and keys. `regroup.py` recomputes all 72 physical point estimates, using subset weights for the Wind contributions, and checks 254 bound endpoints. Independently fitted values in the smaller raw path matched the registered projection to 1.1×10⁻¹² or better on the tested systems. This count is from our own implementations.
- `precision.py` regenerates the 102 bulletin statistics as a separate matrix and checks both simultaneous multipliers with the simulated-panel maxima. It also flags columns within the 94.5th to 95.5th percentile ranks, a descriptive guard against overinterpreting Monte Carlo precision. `label_demo.py` replays the same two X decisions through the general fraction verifier, including 16 label scenarios. `test_cases.py` exercises synthetic enumeration, time rules, shared labels, invalid data and altered submissions.
- The reference environment is CPython 3.11.14, NumPy 2.2.6 and threadpoolctl 3.6.0. The full observation path also uses pandas 2.3.3, SciPy 1.15.3 and scikit-learn 1.7.2, with one CPU thread. The accepted runs on Windows and Linux matched the following checks.

| Check | SHA-256 |
|---|---|
| Full 49-file receipt | `64bcdf13d49f9563eaca2f1cb2553558e67fa2ae7e6bf1cd4c29abc3ae8cf3e5` |
| Public replay receipt | `7d8bc49068ef385f533cc0fa123675a006ec7b468d6ff801cd42e166be9652bc` |
| Physical group sums | `cbefcbd59c63b92ae3404a8a2776f8a8834a17f5554ef18c7c221c04cf269e76` |
| Independent bulletin audit | `65168bc7e95c1ddfb2161596e24062d8c540ea928f7db059fa1b297f0a3c991c` |
| Rational label certificates | `5e08f2420fdca294ebc20999b6d34844bb50c49fd3964ffd70796e3727cfef94` |

## Corrections before distribution

A failed assumption about DAYDSF coverage was already documented in the earlier evening study. No slot is filled from another archive. The new primary comparison repeats the sparse product as originally specified. DAYPRE is reported as a separate follow-up for the entire calendar.

The first pre-score route marked the predecessor of the M1 cycle incorrectly in its direct-pair indicator. The immediately preceding twice-daily slot is P2, without an intervening evening release. The code and both ledger receipts were kept separately. No forecast, schedule or verification changed. All scores are from the corrected ledger.

The first expanded run stopped before export when the transfer summary lacked the task key. The optional smaller refit initially demanded byte equality across floating-point builds, then incorrectly used the constant fallback for the transfer comparison. Neither failed validation produced accepted scores. The final path verifies numerical agreement first and uses the archived numerical predictions to reproduce the exact ledger. Both platforms also compare to independent raw fits. An auxiliary cohort exporter produced last-digit differences from scalar powers. Explicit multiplication restored byte agreement without changing any of the 49 result tables. Synthetic fault tests use memory buffers so they can run with restricted temp directories.

## Recover an offline kit

From a matched source and materials checkout, at the source root run

```sh
python -IBS experiments/fractions/package.py FULL/companions/fractions/reported new-copy.zip
```

Use a fresh output. The builder checks the source projections, collects a fixed file list and writes uncompressed members in lexical order with fixed metadata. Compare the ZIP digest with the distributed digest. Repackaging restores the projections and scientific summaries. Historical NASA versions that are no longer publicly served cannot be inferred from these scores. Use the original cache or disclose the missing edition.
