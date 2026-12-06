# Model Selection, Routing & Multimodal Architectures

Shipping an AI feature with a single hardcoded model—especially the largest reasoning model available—is one of the fastest ways to blow through an enterprise budget and miss latency SLAs. Production AI systems treat model selection as an engineering routing problem across **model tiers**, **sparse architectures**, **modalities**, and **compliance boundaries**.

## 1. The Model Spectrum: SLMs vs. Frontier vs. LRMs

- **Small Language Models (SLMs, ~1B–14B parameters):** Optimized for speed, low cost, and edge or on-premises deployment. Ideal for classification, entity extraction, routing, PII redaction, and template-guided summarization. They deliver low time-to-first-token (TTFT) and cost 10x–30x less per token than frontier models.
- **Frontier General-Purpose Models:** Large dense or sparse models tuned for broad instruction following, synthesis, tool calling, and nuanced writing without excessive test-time thinking overhead.
- **Large Reasoning Models (LRMs):** Models trained to spend **test-time compute** generating hidden or visible reasoning chains before answering. They excel at multi-step planning, math, formal logic, and hard debugging—but they emit many reasoning tokens, increasing both **latency** and **output token cost**.

## 2. Mixture of Experts (MoE): Total vs. Active Parameters

An MoE model replaces a single dense feed-forward network (FFN) with multiple specialized "expert" FFNs and a learned gating network that activates only the top-$k$ experts per token:

- **Memory footprint (VRAM) scales with Total Parameters:** Because any token might route to any expert, all expert weights must stay loaded in GPU memory.
- **Compute & Decode Speed scale with Active Parameters:** Only the selected experts run per token, yielding much faster throughput than a dense model of the same total parameter count.

## 3. Multimodal AI & Vision-Language Models (VLMs)

Modern VLMs tokenize images into **visual patches** alongside text tokens:

- **When VLMs win:** Scanned forms with checkboxes, charts, UI screenshots, and layout-heavy tables where plain OCR loses spatial relationships.
- **Hidden cost:** High-resolution images expand into hundreds or thousands of input patch tokens, increasing prefill latency and input cost. Text-only queries should never pay VLM overhead unnecessarily.

## 4. Hard Constraints Before Optimization

Before optimizing for cost or quality, an enterprise router must enforce **hard policy constraints**:

1. **Modality:** Image inputs require a vision-capable model.
2. **Data Residency & PII:** Regulated workloads (GDPR, HIPAA, air-gapped VPCs) restrict where PII/PHI may be processed.
3. **Latency SLA & Budget Cap:** Requests exceeding `max_latency_ms` or `max_cost_usd` must be rejected from candidate selection—or fail fast with an explicit policy error if no compliant model exists.
