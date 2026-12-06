# Serving Engines, PagedAttention & Disaggregation Trade-Offs

Selecting the wrong serving engine or topology is one of the most expensive mistakes in production AI engineering. Each engine optimizes for a different point in the **throughput, latency, portability, and operational complexity** space.

---

## 1. Serving Engine Comparison Matrix

| Engine | Core Strength | Key Mechanism | Best Fit |
| :--- | :--- | :--- | :--- |
| **vLLM** | High-throughput OpenAI-compatible serving | PagedAttention + Continuous Batching + APC | General enterprise GPU clusters, broad model support |
| **SGLang** | Multi-turn agents, RAG & structured JSON | **RadixAttention** (prefix tree) + FSM decoding | Agentic loops, shared system/repo prefixes, strict schemas |
| **TensorRT-LLM** | Peak NVIDIA latency & throughput | Ahead-of-time kernel fusion, FP8/INT4-AWQ | Latency-critical H100/B200 production with fixed models |
| **llama.cpp / Ollama** | Portability & zero-ops local/edge | **GGUF** quantization, CPU/Metal/CUDA offload | Developer laptops, Apple Silicon, air-gapped single-node |

---

## 2. Diagnosing Production Failure Modes

1. **OOM at Low Concurrency:** Usually caused by contiguous `max_seq_len` KV pre-allocation or unquantized FP16 weights/KV cache. Fix with **PagedAttention**, **FP8 KV cache**, or **INT8/INT4 weight quantization**.
2. **TPOT Jitter Spikes Under Long Prompts:** Caused by **Prefill-Decode interference** in a unified GPU pool. Fix with **chunked prefill** (splitting long prefills into smaller slices) or full **Prefill-Decode Disaggregation** over NVLink/RDMA.
3. **High TTFT on Agentic Loops:** Caused by re-computing identical system prompts and tool schemas on every turn. Fix with **RadixAttention** (SGLang) or **Automatic Prefix Caching** (vLLM).
