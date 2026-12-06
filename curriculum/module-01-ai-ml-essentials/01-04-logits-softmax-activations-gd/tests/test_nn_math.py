import math

import pytest
from nn_math import (
    GDStepResult,
    LinearParams,
    linear_gd_step,
    log_softmax,
    relu,
    sigmoid,
    softmax,
    tanh,
)


def test_activations_including_extreme_inputs() -> None:
    assert sigmoid(0.0) == pytest.approx(0.5)
    assert sigmoid(1000.0) == pytest.approx(1.0)
    assert sigmoid(-1000.0) == pytest.approx(0.0)

    assert tanh(0.0) == pytest.approx(0.0)
    assert tanh(100.0) == pytest.approx(1.0)
    assert tanh(-100.0) == pytest.approx(-1.0)

    assert relu(-3.5) == 0.0
    assert relu(0.0) == 0.0
    assert relu(4.2) == pytest.approx(4.2)


def test_softmax_and_log_softmax_stability() -> None:
    probs = softmax([1000.0, 1001.0, 1002.0])
    assert sum(probs) == pytest.approx(1.0)
    assert probs[2] > probs[1] > probs[0]

    lprobs = log_softmax([1000.0, 1001.0, 1002.0])
    for p, lp in zip(probs, lprobs, strict=True):
        assert math.exp(lp) == pytest.approx(p)

    with pytest.raises(ValueError):
        softmax([])
    with pytest.raises(ValueError):
        log_softmax([])


def test_linear_gd_step_reduces_loss_and_validates() -> None:
    # True line: y = 2x + 1
    xs = [1.0, 2.0, 3.0, 4.0]
    ys = [3.0, 5.0, 7.0, 9.0]
    params = LinearParams(weight=0.0, bias=0.0)

    losses: list[float] = []
    for _ in range(15):
        step = linear_gd_step(xs, ys, params, lr=0.05)
        assert isinstance(step, GDStepResult)
        losses.append(step.loss)
        params = step.params

    assert losses[-1] < losses[0]
    assert params.weight > 1.5

    with pytest.raises(ValueError):
        linear_gd_step([], [], params)
    with pytest.raises(ValueError):
        linear_gd_step([1.0], [1.0, 2.0], params)
    with pytest.raises(ValueError):
        linear_gd_step(xs, ys, params, lr=0.0)
