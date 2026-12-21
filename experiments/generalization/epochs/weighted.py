"""Apply paired bootstrap multiplicities in the same contraction order for every service."""

import numpy as np


def apply_counts(counts, block_totals):
    """Keep the same block order when adding/removing columns and bypass threaded BLAS.

    Equivalent in real arithmetic to counts @ block_totals. Unoptimized einsum
    with a common contraction over a contiguous block axis avoids a vendor-
    specific matrix product. This is also used with annual deletion weights.
    """
    c = np.ascontiguousarray(counts, dtype=np.float64)
    b = np.ascontiguousarray(block_totals.T, dtype=np.float64)
    if c.ndim != 2 or b.ndim != 2 or c.shape[1] != b.shape[1]:
        raise ValueError("Expected draws by blocks and blocks by services")
    return np.einsum("ik,jk->ij", c, b, optimize=False)
