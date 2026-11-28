"""A small, regularized CPU PyTorch logistic model for a single opponent."""

from collections.abc import Collection
from math import log

import torch
from torch import nn

from .opponent import BASE_FOLD, Observation


class FoldModel:
    def __init__(self):
        self.linear = nn.Linear(4, 1, device="cpu")
        self.prior_logit = log(BASE_FOLD / (1 - BASE_FOLD))

    def fit(self, observations: Collection[Observation]) -> None:
        features = torch.tensor([o.wager.features for o in observations], dtype=torch.float32)
        labels = torch.tensor([o.folded for o in observations], dtype=torch.float32)
        # Refit from the same prior so rerunning the UI cannot change a prediction.
        with torch.no_grad():
            self.linear.weight.zero_()
            self.linear.bias.fill_(self.prior_logit)
        self.linear.train()
        optimizer = torch.optim.Adam(self.linear.parameters(), lr=0.10)
        loss_fn = nn.BCEWithLogitsLoss()
        for _ in range(48):
            logits = self.linear(features).squeeze(-1)
            penalty = 0.025 * self.linear.weight.square().sum()
            penalty = penalty + 0.01 * (self.linear.bias - self.prior_logit).square().sum()
            loss = loss_fn(logits, labels) + penalty
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
        self.linear.eval()

    @torch.inference_mode()
    def predict(self, features: tuple[float, ...]) -> float:
        x = torch.tensor(features, dtype=torch.float32)
        return torch.sigmoid(self.linear(x)).item()
