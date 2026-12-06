from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class LinearParams:
    """Parameters for a 1D linear model y_hat = weight * x + bias."""

    weight: float
    bias: float


@dataclass(frozen=True, slots=True)
class GDStepResult:
    """Result of one MSE gradient descent step."""

    params: LinearParams
    loss: float
    grad_weight: float
    grad_bias: float


def sigmoid(x: float) -> float:
    """Compute overflow-safe logistic sigmoid in [0.0, 1.0]."""
    raise NotImplementedError("Implement sigmoid")


def tanh(x: float) -> float:
    """Compute hyperbolic tangent in [-1.0, 1.0]."""
    raise NotImplementedError("Implement tanh")


def relu(x: float) -> float:
    """Compute Rectified Linear Unit: max(0.0, float(x))."""
    raise NotImplementedError("Implement relu")


def softmax(logits: Sequence[float]) -> list[float]:
    """Compute max-shifted numerically stable softmax probabilities.

    Raises ValueError if logits is empty.
    """
    raise NotImplementedError("Implement softmax")


def log_softmax(logits: Sequence[float]) -> list[float]:
    """Compute log-sum-exp numerically stable log-probabilities.

    Raises ValueError if logits is empty.
    """
    raise NotImplementedError("Implement log_softmax")


def linear_gd_step(
    xs: Sequence[float],
    ys: Sequence[float],
    params: LinearParams,
    *,
    lr: float = 0.1,
) -> GDStepResult:
    """Perform one 1D linear MSE gradient descent step.

    Contract:
    - Raises ValueError if xs/ys are empty, have unequal lengths, or lr <= 0.0.
    - loss is the pre-update MSE: (1 / N) * sum((y_hat - y) ** 2).
    - grad_weight = (2 / N) * sum((y_hat - y) * x)
    - grad_bias = (2 / N) * sum(y_hat - y)
    - Returns updated LinearParams(weight - lr * grad_weight, bias - lr * grad_bias).
    """
    raise NotImplementedError("Implement linear_gd_step")
