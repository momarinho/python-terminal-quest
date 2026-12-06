# Logits, Numerically Stable Softmax, Activations & Gradient Descent

Raw model outputs (**logits**) can span arbitrarily large positive or negative numbers. Naive exponentials (`math.exp(z)`) overflow IEEE-754 float64 around `z > 709.78`, crashing inference or producing `NaN`s in production.

## Numerical Stability Tricks

1. **Max-Shifted Softmax**:
   Subtracting `m = max(logits)` from every logit before exponentiating leaves the mathematical probabilities unchanged while guaranteeing the largest exponent is `exp(0) = 1.0`.
2. **Log-Sum-Exp (`log_softmax`)**:
   Computing `log(sum(exp(z_i)))` directly can overflow or underflow. Using `lse = m + log(sum(exp(z_i - m)))`, `log_softmax(z)_i = z_i - lse` stays finite across extreme inputs.
3. **Overflow-Safe Sigmoid**:
   For `x >= 0`, `1 / (1 + exp(-x))` only exponentiates a non-positive number. For `x < 0`, `exp(x) / (1 + exp(x))` only exponentiates a negative number.

## 1D Linear Gradient Descent (MSE)

Given `N` pairs `(x_i, y_i)` and model `y_hat_i = weight * x_i + bias`:
- `loss = (1 / N) * sum((y_hat_i - y_i)^2)`
- `grad_weight = (2 / N) * sum((y_hat_i - y_i) * x_i)`
- `grad_bias = (2 / N) * sum(y_hat_i - y_i)`
- Update: `new_param = param - lr * grad`

## Public Contract (`nn_math.py`)

- `sigmoid(x: float) -> float`: overflow-safe sigmoid in `[0.0, 1.0]`.
- `tanh(x: float) -> float`: hyperbolic tangent in `[-1.0, 1.0]`.
- `relu(x: float) -> float`: `max(0.0, float(x))`.
- `softmax(logits: Sequence[float]) -> list[float]`: max-shifted probabilities summing to `1.0`; raises `ValueError` if `logits` is empty.
- `log_softmax(logits: Sequence[float]) -> list[float]`: log-sum-exp log-probabilities; raises `ValueError` if `logits` is empty.
- `LinearParams(weight: float, bias: float)` and `GDStepResult(params: LinearParams, loss: float, grad_weight: float, grad_bias: float)` (`@dataclass(frozen=True, slots=True)`).
- `linear_gd_step(xs, ys, params, *, lr=0.1) -> GDStepResult`: computes pre-update MSE `loss`, gradients, and updated `LinearParams`. Raises `ValueError` on empty inputs, mismatched lengths, or `lr <= 0.0`.
