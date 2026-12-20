"""Fit a distinct, simple predictor on both lead times. Only NumPy is needed."""

import numpy as np


def candidates(task):
    if task != "D7":
        raise ValueError("This example expects the Table 5 Kp task")

    def fit(train):
        # Smooth each lead and Kp group toward the training prevalence.
        prior = float(train.y.mean())
        table = {}
        for h in (24, 48):
            for k in range(28):
                mask = (train.x[:, 2] == h) & (train.x[:, 1] == k)
                table[h, k] = (train.y[mask].sum() + 20 * prior) / (mask.sum() + 20)

        def predict(batch):
            if batch.y is not None:
                raise ValueError("Prediction batches should be unlabelled")
            public = np.array([table.get((h, k), prior) for k, h in batch.x[:, 1:3]])
            return 0.8 * public + 0.2 * batch.x[:, 0]

        return predict

    return {"smoothed_outlook": fit}
