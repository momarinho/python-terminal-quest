# Enterprise Model Selection Trade-Offs

Selecting a model for an enterprise client is rarely about picking the highest score on a public leaderboard. It is a multi-objective engineering decision balancing **latency SLAs**, **unit economics**, **hardware memory**, and **compliance boundaries**.

## 1. When an SLM Beats a Reasoning Model

Large Reasoning Models (LRMs) trade extra **test-time compute** (hidden or visible thinking tokens) for higher accuracy on open-ended reasoning. For bounded, high-volume tasks—intent classification, entity extraction, PII scrubbing, or schema normalization—those extra thinking tokens add seconds of latency and 10x–30x higher cost with little or no accuracy gain. A fine-tuned 3B–8B SLM meets tight p95 SLAs while keeping unit economics sustainable.

## 2. MoE Sizing: Total VRAM vs. Active Compute

When self-hosting a Mixture of Experts (MoE) model:
- **VRAM capacity** must fit **all** parameters (every expert weight + KV cache + runtime overhead), because dynamic per-token routing can select any expert.
- **Compute & decode latency** scale with **active parameters per token**, making MoE models significantly faster than dense models of equal total size.

## 3. Air-Gapped & Strict Residency Workloads

Zero-Data-Retention (ZDR) agreements with cloud providers do **not** satisfy air-gapped or zero-egress mandates. Those environments require **self-hosted open-weights models** running inside the customer's VPC or on-premises GPU cluster, paired with local retrieval and internal policy enforcement.

## 4. Modality Gating for Multimodal Traffic

Vision-Language Models (VLMs) convert images into visual patch tokens. Routing text-only traffic through a VLM wastes prefill compute; gating by modality keeps text on SLMs and reserves VLMs for genuinely visual inputs.
