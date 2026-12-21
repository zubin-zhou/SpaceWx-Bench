"""Replace build_model with your own network. Output one scalar per row."""
import numpy as np
import torch
from torch import nn


def build_model(width):
    return nn.Sequential(nn.Linear(width, 32), nn.ReLU(), nn.Linear(32, 1))


def fit_network(train, binary):
    torch.set_num_threads(1)
    torch.manual_seed(42)
    x = train.x.astype(float)
    mask = train.mask
    count = mask.sum(0).clip(min=1)
    mean = np.where(mask, x, 0).sum(0) / count
    std = np.sqrt((np.where(mask, x - mean, 0)**2).sum(0) / count)
    std[std < 1e-8] = 1

    def features(batch):
        valid = np.isfinite(batch.x)
        values = np.where(valid, (batch.x - mean) / std, 0)
        return torch.tensor(np.column_stack((values, ~valid)), dtype=torch.float64)

    inputs = features(train)
    offset, scale = (0., 1.) if binary else (train.y.mean(), max(train.y.std(), 1e-8))
    targets = torch.tensor((train.y - offset) / scale, dtype=torch.float64)
    weights = torch.tensor(train.weight, dtype=torch.float64)
    model = build_model(inputs.shape[1]).double()
    optimizer = torch.optim.Adam(model.parameters(), lr=0.01)
    criterion = (nn.BCEWithLogitsLoss if binary else nn.MSELoss)(reduction="none")
    for epoch in range(80):
        optimizer.zero_grad()
        loss = criterion(model(inputs).flatten(), targets)
        objective = (weights * loss).sum() / weights.sum()
        objective.backward()
        optimizer.step()

    model.eval()

    @torch.no_grad()
    def predict(batch):
        scores = model(features(batch)).flatten()
        return (scores.sigmoid() if binary else offset + scale * scores).numpy()

    return predict


def candidates(task):
    return {"mlp": lambda train: fit_network(train, task in {"D4", "D5", "D7"})}
