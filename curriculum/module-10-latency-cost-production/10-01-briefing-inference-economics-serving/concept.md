# Inference Economics, KV Cache, Batching & Serving Engines

Moving an LLM from a single-user notebook to production is fundamentally a **systems and economics engineering** problem. Customers rarely care about raw FLOPs; they care about **Time-to-First-Token (TTFT)**, **Time-Per-Output-Token (TPOT)**, **throughput (tokens/s)**, and **cost per 1M tokens**.

---

## 1. Prefill vs. Decode: Two Different Physics Regimes

Every autoregressive LLM request runs in two distinct phases:

| Phase | What Happens | Bottleneck | Primary Latency Metric |
| :--- | :--- | :--- | :--- |
| **Prefill** | Processes all `P` prompt tokens in parallel to populate the initial KV cache and emit token 1 | **Compute-bound** (Tensor Core FLOPs) | **TTFT** (Time-to-First-Token) |
| **Decode** | Generates 1 token per step autoregressively, reading model weights + entire KV cache from HBM | **Memory-bandwidth-bound** (HBM GB/s) | **TPOT** (Time-Per-Output-Token) |

End-to-end latency is approximately:
$$\text{E2E} \approx \text{TTFT} + (\text{output\_tokens} - 1) \times \text{TPOT}$$

Because decode is memory-bandwidth-bound at small batch sizes, batching multiple requests together amortizes the cost of loading model weights from HBM—boosting throughput with minimal impact on TPOT until the GPU hits its compute roof or VRAM capacity limit.

---

## 2. GPU Memory & KV Cache Sizing

GPU VRAM must hold three things simultaneously:
1. **Model Weights:** `num_params * bytes_per_param` (`2` bytes for FP16/BF16, `1` byte for INT8/FP8, `0.5` bytes for INT4/4-bit GGUF).
2. **KV Cache:** For each active token across `L` layers, `H_kv` key-value heads (using Grouped-Query Attention, GQA), and `D` head dimension:
   $$\text{KV bytes per token} = 2 \times L \times H_{\text{kv}} \times D \times \text{bytes\_per\_kv\_elem}$$
3. **Activations & CUDA Runtime Overhead:** Typically 1–4 GB depending on batch size and workspace buffers.

**Why PagedAttention Matters:** Naive engines pre-allocate a contiguous buffer of `max_seq_len` per request. If `max_seq_len = 8192` but average output is `400` tokens, over 80% of KV VRAM sits unused (internal fragmentation). **PagedAttention** (introduced by vLLM) splits KV cache into fixed-size blocks (e.g., 16 tokens/block) mapped via a logical-to-physical block table, cutting waste to under 4% and multiplying concurrent batch capacity.

---

## 3. Continuous Batching & Prefill-Decode Disaggregation

* **Static Batching:** Waits for a full batch, runs prefill, and decodes until the *longest* sequence in the batch hits EOS. Short requests sit idle waiting for long ones (**head-of-line blocking**), wasting decode slots.
* **Continuous (Iteration-Level) Batching:** Schedules at every decode step. As soon as a sequence finishes, its slot is freed and a waiting request enters immediately.
* **Prefill-Decode Disaggregation:** In a unified pool, a sudden 32k-token prefill stalls all co-located decode steps, causing TPOT jitter spikes. Disaggregated serving dedicates separate **Prefill** and **Decode** GPU pools, transferring the prefilled KV cache over NVLink/RDMA so long prompts never degrade interactive decode latency.

---

## 4. Speculative Decoding & Prefix Caching

* **Speculative Decoding:** Uses a small, fast draft model (or multi-token prediction head) to propose $\gamma$ candidate tokens, then verifies all $\gamma$ tokens in a **single parallel target-model forward pass** via rejection sampling. Because decode is bandwidth-bound, verifying $\gamma$ tokens costs nearly the same as 1 step—delivering 1.5x–3x decode speedup with **zero change to the target output distribution**.
* **Automatic Prefix Caching (APC / RadixAttention):** Agentic loops, multi-turn chat, and RAG pipelines repeat the same system prompt and retrieved context across requests. Reusing cached KV blocks eliminates redundant prefill compute and cuts TTFT dramatically.

---

## 5. Quantization & Serving Engine Selection

* **Quantization:**
  * **FP16 / BF16 (2 B/param):** Full precision baseline.
  * **INT8 / FP8 (1 B/param):** ~2x VRAM savings, negligible quality loss on modern GPUs.
  * **INT4 / AWQ / GPTQ / GGUF Q4 (0.5 B/param):** ~4x weight reduction, enabling 70B models on a single 48 GB GPU with careful calibration.
* **Serving Engines:**
  * **vLLM:** Industry standard for high-throughput OpenAI-compatible serving with PagedAttention, continuous batching, and automatic prefix caching.
  * **SGLang:** Excels at multi-turn/agentic workloads via **RadixAttention** (tree-structured KV prefix reuse) and zero-overhead constrained JSON/FSM decoding.
  * **TensorRT-LLM:** Maximum NVIDIA kernel fusion, FP8/INT4-AWQ optimization, and lowest latency for fixed production topologies (higher build/ops complexity).
  * **llama.cpp / Ollama:** C++/GGUF runtime ideal for local workstations, Apple Silicon, CPU/hybrid offload, and air-gapped edge deployments.
