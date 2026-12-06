# Briefing: ML Essentials for Forward-Deployed Engineers

Even when an engagement centers on LLMs or agentic workflows, customer data teams still evaluate you on core machine learning literacy. You will routinely scope tabular classifiers, audit feature pipelines, diagnose training curves, and explain why a model works—or fails—in production.

## 1. Learning Paradigms

- **Supervised Learning**: Learns a mapping `f(X) -> y` from labeled examples.
  - **Classification** predicts discrete categories (e.g., churn vs. retain, fraud vs. legitimate).
  - **Regression** predicts continuous numeric quantities (e.g., expected order value, delivery ETA).
- **Unsupervised Learning**: Discovers hidden structure in unlabeled inputs `X` (e.g., customer segmentation via clustering, anomaly detection, dimensionality reduction).
- **Reinforcement Learning (RL)**: An agent interacts with an environment over sequential steps, choosing actions to maximize cumulative scalar **reward** rather than learning from static ground-truth labels.

## 2. Feature Engineering & Data Hygiene

Raw logs and database tables rarely feed directly into a model. **Feature engineering** transforms raw fields into informative numeric representations:
- Handling missing values explicitly rather than letting nulls silently corrupt aggregations.
- Encoding categorical columns (e.g., plan tier or region) deterministically so training and serving agree on column order.
- Scaling or normalizing numeric features when optimization depends on feature magnitude.
- Preventing **data leakage**: any statistic (mean, vocabulary, category list) computed across the validation or test split leaks future/held-out information into training and inflates offline scores.

## 3. The Bias-Variance Tradeoff

Every predictive model balances two sources of error:
- **Bias (Underfitting)**: The model's assumptions are too rigid to capture the underlying signal. Both training error and validation error remain high.
- **Variance (Overfitting)**: The model is overly sensitive to noise in the training sample. Training error is very low, while validation error is substantially higher.

## 4. Training Loops: Epochs, Batches, and Iterations

Iterative optimization (such as mini-batch gradient descent) processes data in structured passes:
- **Batch size**: Number of examples processed before computing one gradient update.
- **Iteration (step)**: A single parameter update on one mini-batch.
- **Epoch**: One complete pass over the entire training dataset (`iterations_per_epoch = ceil(N / batch_size)`).

## 5. Neural Networks & Activation Functions

A neural network composes affine transformations (`W @ x + b`) with element-wise **activation functions**:
- Without non-linear activations, stacking linear layers collapses algebraically into a single linear transformation.
- **ReLU** (`max(0, z)`): Fast, sparse, avoids saturation for positive inputs; common in hidden layers.
- **Sigmoid** (`1 / (1 + e^-z)`): Maps real values into `(0, 1)`, useful for binary probability outputs.
- **Tanh** (`(e^z - e^-z) / (e^z + e^-z)`): Zero-centered output in `(-1, 1)`.
- **Softmax**: Converts a vector of raw multi-class scores (**logits**) into a probability distribution summing to `1.0`.
