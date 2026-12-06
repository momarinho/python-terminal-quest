# LoRA Adapter Math, Trainable Ratio & QLoRA VRAM Sizing

Low-Rank Adaptation (**LoRA**) freezes a pretrained weight matrix $W \in \mathbb{R}^{d_{\text{out}} \times d_{\text{in}}}$ and learns two small matrices $B \in \mathbb{R}^{d_{\text{out}} \times r}$ and $A \in \mathbb{R}^{r \times d_{\text{in}}}$ where $r \ll \min(d_{\text{in}}, d_{\text{out}})$. **QLoRA** further quantizes the frozen base weights to 4-bit while keeping trainable adapters in 16-bit and optimizer states in 32-bit.

## Contract Specification (`lora_math.py`)

Implement these four pure-Python functions (zero third-party libraries):

### 1. `matmul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]`
- Computes the matrix product $A \times B$ for 2D lists of floats.
- Raises `ValueError` if either matrix is empty, has empty rows, is ragged (inconsistent row lengths), or if `len(a[0]) != len(b)`.

### 2. `merge_lora_weights(base_w, lora_b, lora_a, alpha) -> list[list[float]]`
- Computes $W' = W + \frac{\alpha}{r} (B \times A)$, where:
  - `base_w` has shape `(out_features, in_features)`
  - `lora_b` has shape `(out_features, r)`
  - `lora_a` has shape `(r, in_features)`
- Raises `ValueError` if any matrix is empty/ragged, if `r <= 0`, or if dimensions do not align (`len(lora_b) != len(base_w)`, `len(lora_b[0]) != len(lora_a)`, or `len(lora_a[0]) != len(base_w[0])`).
- Returns a new `list[list[float]]` without mutating `base_w`.

### 3. `compute_trainable_ratio(total_base_params: int, in_features: int, out_features: int, rank: int, num_adapted_matrices: int) -> dict`
- Raises `ValueError` if `total_base_params <= 0`, `in_features <= 0`, `out_features <= 0`, `rank <= 0`, or `num_adapted_matrices < 0`.
- Formulas:
  - `lora_params = num_adapted_matrices * rank * (in_features + out_features)`
  - `total_params = total_base_params + lora_params`
  - `trainable_ratio = lora_params / total_params`
- Returns:
  ```python
  {
      "lora_params": int,
      "total_params": int,
      "trainable_ratio": float,  # rounded to 6 decimal places
  }
  ```

### 4. `estimate_qlora_vram_gb(total_base_params: int, lora_params: int, quant_bits: int = 4, optimizer_bytes_per_trainable_param: int = 8, activation_overhead_gb: float = 1.5, gpu_vram_gb: float = 24.0) -> dict`
- Raises `ValueError` if `total_base_params <= 0`, `lora_params < 0`, `quant_bits <= 0`, `optimizer_bytes_per_trainable_param < 0`, `activation_overhead_gb < 0`, or `gpu_vram_gb <= 0`.
- Uses binary GiB (`1024 ** 3` bytes):
  - `base_bytes = total_base_params * (quant_bits / 8)`
  - `trainable_bytes = lora_params * (2 + 2 + optimizer_bytes_per_trainable_param)` (2 bytes bf16 adapter weights + 2 bytes bf16 gradients + optimizer state bytes)
  - `base_model_gb = round(base_bytes / (1024 ** 3), 4)`
  - `trainable_overhead_gb = round(trainable_bytes / (1024 ** 3), 4)`
  - `total_vram_gb = round((base_bytes + trainable_bytes) / (1024 ** 3) + activation_overhead_gb, 4)`
  - `fits = total_vram_gb <= gpu_vram_gb`
  - `headroom_gb = round(gpu_vram_gb - total_vram_gb, 4)`
- Returns:
  ```python
  {
      "base_model_gb": float,
      "trainable_overhead_gb": float,
      "activation_overhead_gb": float,
      "total_vram_gb": float,
      "fits": bool,
      "headroom_gb": float,
  }
  ```
