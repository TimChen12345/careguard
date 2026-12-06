"""NumPy multilayer perceptron for English-labelled IMU classification."""

from __future__ import annotations

import math
from typing import Any

import numpy as np


def softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exponent = np.exp(np.clip(shifted, -50.0, 50.0))
    return exponent / np.sum(exponent, axis=1, keepdims=True)


class NeuralNetworkClassifier:
    """A small two-hidden-layer MLP trained with mini-batch gradient descent."""

    def __init__(
        self,
        input_size: int,
        output_size: int,
        hidden_sizes: tuple[int, int] = (64, 32),
        seed: int = 42,
        learning_rate: float = 0.002,
        epochs: int = 450,
        batch_size: int = 32,
        l2: float = 1e-4,
    ) -> None:
        self.rng = np.random.default_rng(seed)
        self.learning_rate = learning_rate
        self.epochs = epochs
        self.batch_size = batch_size
        self.l2 = l2
        h1, h2 = hidden_sizes
        self.weights = [
            self.rng.normal(0, math.sqrt(2.0 / input_size), (input_size, h1)),
            self.rng.normal(0, math.sqrt(2.0 / h1), (h1, h2)),
            self.rng.normal(0, math.sqrt(2.0 / h2), (h2, output_size)),
        ]
        self.biases = [np.zeros(h1), np.zeros(h2), np.zeros(output_size)]

    def forward(self, x: np.ndarray) -> tuple[np.ndarray, dict[str, np.ndarray]]:
        z1 = x @ self.weights[0] + self.biases[0]
        a1 = np.maximum(z1, 0.0)
        z2 = a1 @ self.weights[1] + self.biases[1]
        a2 = np.maximum(z2, 0.0)
        logits = a2 @ self.weights[2] + self.biases[2]
        return logits, {"x": x, "z1": z1, "a1": a1, "z2": z2, "a2": a2}

    def loss(self, x: np.ndarray, y: np.ndarray) -> float:
        probabilities = softmax(self.forward(x)[0])
        data_loss = -float(np.mean(np.log(np.clip(probabilities[np.arange(len(y)), y], 1e-12, 1.0))))
        regularisation = self.l2 * sum(float(np.sum(weight * weight)) for weight in self.weights) / 2.0
        return data_loss + regularisation

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        return softmax(self.forward(x)[0])

    def fit(
        self,
        x: np.ndarray,
        y: np.ndarray,
        validation_x: np.ndarray,
        validation_y: np.ndarray,
    ) -> dict[str, Any]:
        best_validation_loss = float("inf")
        best_weights: list[np.ndarray] | None = None
        best_biases: list[np.ndarray] | None = None
        history: list[dict[str, float]] = []
        patience = 80
        stale_epochs = 0

        for epoch in range(self.epochs):
            order = self.rng.permutation(len(x))
            for start in range(0, len(x), self.batch_size):
                indices = order[start : start + self.batch_size]
                batch_x = x[indices]
                batch_y = y[indices]
                logits, cache = self.forward(batch_x)
                probabilities = softmax(logits)
                probabilities[np.arange(len(batch_y)), batch_y] -= 1.0
                probabilities /= len(batch_y)

                grad_w3 = cache["a2"].T @ probabilities + self.l2 * self.weights[2]
                grad_b3 = np.sum(probabilities, axis=0)
                grad_a2 = probabilities @ self.weights[2].T
                grad_z2 = grad_a2 * (cache["z2"] > 0)
                grad_w2 = cache["a1"].T @ grad_z2 + self.l2 * self.weights[1]
                grad_b2 = np.sum(grad_z2, axis=0)
                grad_a1 = grad_z2 @ self.weights[1].T
                grad_z1 = grad_a1 * (cache["z1"] > 0)
                grad_w1 = cache["x"].T @ grad_z1 + self.l2 * self.weights[0]
                grad_b1 = np.sum(grad_z1, axis=0)

                gradients_w = [grad_w1, grad_w2, grad_w3]
                gradients_b = [grad_b1, grad_b2, grad_b3]
                for index in range(3):
                    self.weights[index] -= self.learning_rate * gradients_w[index]
                    self.biases[index] -= self.learning_rate * gradients_b[index]

            train_loss = self.loss(x, y)
            validation_loss = self.loss(validation_x, validation_y)
            history.append({"epoch": float(epoch + 1), "train_loss": train_loss, "validation_loss": validation_loss})

            if validation_loss < best_validation_loss - 1e-6:
                best_validation_loss = validation_loss
                best_weights = [weight.copy() for weight in self.weights]
                best_biases = [bias.copy() for bias in self.biases]
                stale_epochs = 0
            else:
                stale_epochs += 1
                if stale_epochs >= patience:
                    break

        if best_weights is not None and best_biases is not None:
            self.weights = best_weights
            self.biases = best_biases
        return {"epochs_trained": len(history), "history_tail": history[-10:]}
