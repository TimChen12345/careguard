"""PyTorch architecture and loader for Turning Stability checkpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import torch
from torch import nn


class TurningStabilityMLP(nn.Module):
    """One-hidden-layer MLP matching the Stage 5 neural-network layout."""

    def __init__(self, input_size: int, hidden_size: int) -> None:
        super().__init__()
        self.fc1 = nn.Linear(input_size, hidden_size)
        self.activation = nn.Tanh()
        self.fc2 = nn.Linear(hidden_size, 1)

    def forward(self, features: torch.Tensor) -> torch.Tensor:
        return self.fc2(self.activation(self.fc1(features)))


def load_checkpoint(
    path: str | Path, device: str = "cpu"
) -> tuple[TurningStabilityMLP, dict[str, Any]]:
    """Load a Turning Stability .pth checkpoint and return model plus metadata."""

    checkpoint = torch.load(path, map_location=device, weights_only=True)
    feature_names = checkpoint["feature_names"]
    model = TurningStabilityMLP(
        input_size=len(feature_names),
        hidden_size=checkpoint["hidden_size"],
    )
    model.load_state_dict(checkpoint["model_state_dict"])
    model.to(device)
    model.eval()
    return model, checkpoint
