# Whiteboard Architecture: Cloud API vs. Self-Hosted GPU vs. TPU/LPU/NPU

In customer architecture reviews, FDEs rarely debate syntax—they defend **latency budgets, data residency boundaries, unit economics, and blast-radius isolation** on a whiteboard.

---

## 1. Deployment & Accelerator Decision Matrix

| Requirement | Recommended Substrate | Why |
| :--- | :--- | :--- |
| **Frontier reasoning, spiky traffic, zero ops team** | **Managed Cloud API** | Instant elasticity, zero idle GPU cost, access to 70B–1T+ MoE models |
| **Strict VPC / regulatory residency + custom fine-tuned 70B** | **Self-Hosted GPU (vLLM / TensorRT-LLM)** | Data never leaves customer VPC; continuous batching + PagedAttention |
| **Sub-100ms TPOT real-time voice or live coding stream** | **LPU (SRAM-first) or small quantized GPU** | Eliminates external HBM decode bottleneck for hundreds of tok/s |
| **High-throughput offline batch scoring / pretraining** | **TPU Pod or multi-GPU batch cluster** | Systolic MXUs + ICI interconnect maximize FLOPS/dollar at high batch size |
| **Air-gapped, offline, or zero-egress mobile/edge** | **On-Device NPU (INT4/INT8 1B–7B)** | Zero network latency, zero token fees, strictest privacy boundary |

---

## 2. Failover & Blast-Radius Isolation

Never let one noisy tenant or degraded upstream provider take down the entire platform:

* **Per-Provider Circuit Breakers:** Isolate upstream 429/5xx storms so failing providers trip `OPEN` and traffic cascades immediately to a secondary region or vendor.
* **Tenant Bulkheads & Rate/USD Caps:** Enforce per-tenant sliding-window rate limits and `Decimal` USD ceilings at the gateway edge so one runaway customer script cannot exhaust shared provider quotas.
* **Graceful Non-AI Degradation:** For critical workflows (e.g., clinical triage or payment routing), define a deterministic rule-based or cached fallback when all LLM providers are `OPEN`.

---

## Recommended FDE Reading

* [How does an LLM Gateway work?](https://outcomeschool.com/blog/llm-gateway)
* [What is LLM Routing? How to Send Each Query to the Right LLM](https://outcomeschool.com/blog/llm-routing)
* [Prefill vs Decode: LLM Inference Optimization](https://outcomeschool.com/blog/prefill-vs-decode-llm-inference-optimization)
