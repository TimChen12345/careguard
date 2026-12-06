"""NumPy random-forest classifier for English-labelled IMU data."""

from __future__ import annotations

import math
from typing import Any

import numpy as np


class DecisionTree:
    """A compact Gini-split decision tree used by the random forest."""

    def __init__(
        self,
        class_count: int,
        max_depth: int,
        min_samples_split: int,
        min_samples_leaf: int,
        max_features: int,
        seed: int,
    ) -> None:
        self.class_count = class_count
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split
        self.min_samples_leaf = min_samples_leaf
        self.max_features = max_features
        self.rng = np.random.default_rng(seed)
        self.root: dict[str, Any] | None = None

    def gini(self, labels: np.ndarray) -> float:
        if len(labels) == 0:
            return 0.0
        counts = np.bincount(labels, minlength=self.class_count).astype(float)
        probabilities = counts / len(labels)
        return float(1.0 - np.sum(probabilities * probabilities))

    def leaf(self, labels: np.ndarray) -> dict[str, Any]:
        counts = np.bincount(labels, minlength=self.class_count).astype(float)
        probabilities = counts / max(1.0, float(np.sum(counts)))
        return {"leaf": True, "probabilities": probabilities}

    def best_split(self, x: np.ndarray, y: np.ndarray) -> tuple[int, float] | None:
        feature_count = x.shape[1]
        candidate_features = self.rng.choice(
            feature_count,
            size=min(self.max_features, feature_count),
            replace=False,
        )
        best_score = float("inf")
        best: tuple[int, float] | None = None

        for feature in candidate_features:
            values = x[:, feature]
            if np.allclose(values, values[0]):
                continue
            thresholds = np.unique(np.quantile(values, np.linspace(0.1, 0.9, 9)))
            for threshold in thresholds:
                left = values <= threshold
                right = ~left
                if np.sum(left) < self.min_samples_leaf or np.sum(right) < self.min_samples_leaf:
                    continue
                score = (
                    len(y[left]) * self.gini(y[left])
                    + len(y[right]) * self.gini(y[right])
                ) / len(y)
                if score < best_score:
                    best_score = score
                    best = (int(feature), float(threshold))
        return best

    def build(self, x: np.ndarray, y: np.ndarray, depth: int) -> dict[str, Any]:
        if depth >= self.max_depth or len(y) < self.min_samples_split or len(np.unique(y)) == 1:
            return self.leaf(y)

        split = self.best_split(x, y)
        if split is None:
            return self.leaf(y)
        feature, threshold = split
        left_mask = x[:, feature] <= threshold
        right_mask = ~left_mask
        if np.sum(left_mask) < self.min_samples_leaf or np.sum(right_mask) < self.min_samples_leaf:
            return self.leaf(y)
        return {
            "leaf": False,
            "feature": feature,
            "threshold": threshold,
            "left": self.build(x[left_mask], y[left_mask], depth + 1),
            "right": self.build(x[right_mask], y[right_mask], depth + 1),
        }

    def fit(self, x: np.ndarray, y: np.ndarray) -> None:
        self.root = self.build(x, y, 0)

    def predict_one(self, row: np.ndarray, node: dict[str, Any] | None = None) -> np.ndarray:
        current = self.root if node is None else node
        if current is None:
            raise RuntimeError("Decision tree was not fitted")
        if current["leaf"]:
            return current["probabilities"]
        if row[current["feature"]] <= current["threshold"]:
            return self.predict_one(row, current["left"])
        return self.predict_one(row, current["right"])

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        return np.vstack([self.predict_one(row) for row in x])


class RandomForestClassifier:
    """A bootstrap-aggregated ensemble of compact decision trees."""

    def __init__(
        self,
        class_count: int,
        n_trees: int = 60,
        max_depth: int = 10,
        min_samples_split: int = 4,
        min_samples_leaf: int = 2,
        seed: int = 42,
    ) -> None:
        self.class_count = class_count
        self.n_trees = n_trees
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split
        self.min_samples_leaf = min_samples_leaf
        self.seed = seed
        self.trees: list[DecisionTree] = []

    def fit(self, x: np.ndarray, y: np.ndarray) -> None:
        rng = np.random.default_rng(self.seed)
        self.trees = []
        max_features = max(1, int(math.sqrt(x.shape[1])))
        for tree_index in range(self.n_trees):
            sample_indices = rng.integers(0, len(x), size=len(x))
            tree = DecisionTree(
                class_count=self.class_count,
                max_depth=self.max_depth,
                min_samples_split=self.min_samples_split,
                min_samples_leaf=self.min_samples_leaf,
                max_features=max_features,
                seed=self.seed + tree_index + 1,
            )
            tree.fit(x[sample_indices], y[sample_indices])
            self.trees.append(tree)

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        if not self.trees:
            raise RuntimeError("Random forest was not fitted")
        probabilities = np.zeros((len(x), self.class_count), dtype=float)
        for tree in self.trees:
            probabilities += tree.predict_proba(x)
        return probabilities / len(self.trees)
