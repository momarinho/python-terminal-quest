# Briefing: End-to-End AI System Design, Model Serving & Hardware Infra

Forward-Deployed Engineers (FDEs) rarely lose production deals because of a bad prompt—they lose them when an AI system stalls under concurrent load, blows through its token budget, violates data residency, or runs on the wrong compute substrate. Designing production AI systems requires reasoning end-to-end from **client streaming**, through the **LLM Gateway** and **serving engine**, down to the **silicon** executing matrix multiplications.

---

## 1. End-to-End AI System Architecture

A production AI request traverses four distinct layers:

1. **Client & Edge Layer:** Streams tokens over HTTP Server-Sent Events (`Content-Type: text/event-stream`) so perceived wait collapses to **Time to First Token (TTFT)** rather than full generation time.
2. **LLM Gateway (Control Plane):** Terminates virtual API keys, scrubs PII/secrets before egress, enforces per-tenant rate limits and `Decimal` USD caps, checks exact-prefix or semantic caches, routes across providers with circuit breakers, and proxies SSE streams with disconnect cancellation.
3. **Model Serving Engine (Data Plane — e.g., vLLM, TGI, TensorRT-LLM):** Schedules requests onto accelerators using **continuous batching** (refilling finished slots per decode step), **chunked prefill** (interleaving long-prompt prefill with active decode steps), and **PagedAttention** (allocating KV cache in fixed ~16-token blocks to eliminate contiguous memory fragmentation).
4. **Hardware Substrate:** Executes the tensor operations—Cloud **GPUs**, **TPUs**, **LPUs**, or on-device **NPUs**.

---

## 2. Serving Latency Physics: Prefill vs. Decode

Scope every customer SLA using the two-phase latency equation:

$$\text{End-to-End Latency} = \text{TTFT} + (\text{output\_tokens} - 1) \times \text{TPOT}$$

| Phase | Workload Profile | Hardware Bottleneck | SLA Metric |
| :--- | :--- | :--- | :--- |
| **Prefill** | Processes all prompt tokens in parallel to populate the KV cache | **Compute-bound** (~90%+ math core utilization) | **TTFT** (Time to First Token) |
| **Decode** | Generates one token at a time, streaming model weights + KV cache each step | **Memory-bandwidth-bound** (~20–40% compute utilization) | **TPOT** (Time Per Output Token) & throughput |

Because **exact-prefix KV caching** reuses computed KV blocks only when prompts are byte-identical from token 0, placing volatile per-request metadata (timestamps, request IDs, user emails) at the start of a prompt invalidates the entire prefix cache and forces expensive re-prefill.

---

## 3. Hardware Accelerators: GPUs, CUDA Kernels, TPUs, LPUs & NPUs

Choosing compute is a physics and economics trade-off, not a brand preference:

* **GPUs & Custom CUDA Kernels (NVIDIA H100/B200, AMD MI300X):**
  * Thousands of parallel SIMT and **Tensor Cores** paired with high-bandwidth memory (**HBM3/HBM3e**).
  * **CUDA kernels** (like **FlashAttention**) fuse $QK^T$, softmax, and $V$ multiplication inside fast on-chip **SRAM**, avoiding repeated round-trips to slower HBM. Custom quantized GEMM kernels (FP8/INT4) shrink weight traffic during memory-bandwidth-bound decode.
  * *Best for:* Flexible general-purpose training, multi-tenant vLLM serving, and custom model architectures.
* **TPUs (Google Tensor Processing Units):**
  * Domain-specific ASICs built around massive **systolic-array Matrix Multiply Units (MXUs)** and high-bandwidth **Inter-Chip Interconnect (ICI)** meshes.
  * *Best for:* Large-scale pretraining and high-throughput, predictable batch inference where models fit neatly into systolic dataflows.
* **LPUs (Language Processing Units, e.g., Groq):**
  * Deterministic, compiler-scheduled architecture that keeps model weights in ultra-fast on-chip **SRAM** rather than external HBM.
  * Eliminates the HBM memory-bandwidth wall during decode, achieving ultra-low **TPOT** (hundreds of tokens/sec per stream), at the cost of requiring multiple linked chips to hold large parameter counts.
  * *Best for:* Real-time voice agents, live coding assistants, and ultra-low-latency interactive workflows.
* **NPUs (Neural Processing Units — Apple Neural Engine, Qualcomm Hexagon, Intel/AMD NPUs):**
  * Low-power on-device accelerators designed for **INT4/INT8 quantized** small language models (1B–8B parameters) directly on phones, laptops, and edge appliances.
  * *Best for:* Strict data residency (zero cloud egress), offline operation, zero marginal API token cost, and battery-constrained devices.

---

## 4. Cloud API vs. Self-Hosted GPU vs. On-Device NPU

| Dimension | Managed Cloud API | Self-Hosted GPU / LPU | On-Device NPU |
| :--- | :--- | :--- | :--- |
| **CapEx / Idle Cost** | Zero idle cost; pay per token | High fixed GPU lease / cluster ops | Zero server cost (user hardware) |
| **Burst Elasticity** | Instant (bounded by provider 429s) | Slow (GPU cold starts & autoscaling) | Scales 1:1 with client devices |
| **Data Residency** | Leaves VPC (BAA/DPA required) | Full VPC / air-gapped control | Strictest (data never leaves device) |
| **Model Quality** | Frontier reasoning (70B–1T+ MoE) | Open-weights (8B–70B+ quantized) | Small quantized models (1B–8B) |

Skip over-engineering: a low-traffic internal tool does not need a disaggregated prefill/decode GPU cluster, and a strict air-gapped medical device cannot rely on public Cloud APIs regardless of frontier quality.

---

## Recommended FDE Reading

* [Prefill vs Decode: LLM Inference Optimization](https://outcomeschool.com/blog/prefill-vs-decode-llm-inference-optimization)
* [How does Prompt Caching work?](https://outcomeschool.com/blog/how-does-prompt-caching-work)
* [How does an LLM Gateway work?](https://outcomeschool.com/blog/llm-gateway)
* [What is LLM Routing? How to Send Each Query to the Right LLM](https://outcomeschool.com/blog/llm-routing)
* [How does Token Streaming work?](https://outcomeschool.com/blog/how-does-token-streaming-work)
