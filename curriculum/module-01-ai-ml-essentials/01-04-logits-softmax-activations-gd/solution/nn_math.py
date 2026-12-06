from __future__ import annotations

import math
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
    if x >= 0.0:
        return 1.0 / (1.0 + math.exp(-x))
    z = math.exp(x)
    return z / (1.0 + z)


def tanh(x: float) -> float:
    """Compute hyperbolic tangent in [-1.0, 1.0]."""
    return math.tanh(x)


def relu(x: float) -> float:
    """Compute Rectified Linear Unit: max(0.0, float(x))."""
    return float(x) if x > 0.0 else 0.0


def softmax(logits: Sequence[float]) -> list[float]:
    """Compute max-shifted numerically stable softmax probabilities."""
    if not logits:
        raise ValueError("logits must not be empty")
    m = max(logits)
    exps = [math.exp(z - m) for z in logits]
    total = sum(exps)
    return [e / total for e in exps]


def log_softmax(logits: Sequence[float]) -> list[float]:
    """Compute log-sum-exp numerically stable log-probabilities."""
    if not logits:
        raise ValueError("logits must not be empty")
    m = max(logits)
    lse = m + math.log(sum(math.exp(z - m) for z in logits))
    return [z - lse for z in logits]


def linear_gd_step(
    xs: Sequence[float],
    ys: Sequence[float],
    params: LinearParams,
    *,
    lr: float = 0.1,
) -> GDStepResult:
    """Perform one 1D linear MSE gradient descent step."""
    if not xs or not ys:
        raise ValueError("xs and ys must not be empty")
    if len(xs) != len(ys):
        raise ValueError("xs and ys must have the same length")
    if lr <= 0.0:
        raise ValueError("lr must be > 0.0")

    n = len(xs)
    sq_err = 0.0
    dw = 0.0
    db = 0.0
    for x, y in zip(xs, ys, strict=True):
        err = (params.weight * x + params.bias) - y
        sq_err += err * err
        dw += err * x
        db += err

    loss = sq_err / n
    grad_weight = (2.0 / n) * dw
    grad_bias = (2.0 / n) * db
    updated = LinearParams(
        weight=params.weight - lr * grad_weight,
        bias=params.bias - lr * grad_bias,
    )
    return GDStepResult(
        params=updated,
        loss=loss,
        grad_weight=grad_weight,
        grad_bias=grad_bias,
    )
