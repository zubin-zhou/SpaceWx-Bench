"""Linear (ridge-regularized) baseline on lagged features."""

from __future__ import annotations

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler


class RidgeBaseline:
    def __init__(self, alpha: float = 1.0):
        self.scaler = StandardScaler()
        self.model = Ridge(alpha=alpha)

    def fit(self, X: np.ndarray, y: np.ndarray, meta: dict | None = None) -> "RidgeBaseline":
        Xs = self.scaler.fit_transform(X)
        self.model.fit(Xs, y)
        return self

    def predict(self, X: np.ndarray, meta: dict | None = None) -> np.ndarray:
        return self.model.predict(self.scaler.transform(X))
