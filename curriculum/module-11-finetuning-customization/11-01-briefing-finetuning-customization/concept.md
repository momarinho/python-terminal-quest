# Fine-Tuning & Model Customization

Forward-Deployed Engineers (FDEs) frequently hear the same opening request from enterprise customers: *"We want to fine-tune a model on our internal data."* In production, **customization is a ladder**, and climbing it prematurely burns GPU budget, introduces stale facts, and creates maintenance debt.

## 1. The Customization Ladder: Prompting vs. RAG vs. Fine-Tuning

Before touching model weights, always exhaust cheaper, faster-to-iterate layers:

| Layer | Best For | Weaknesses |
| :--- | :--- | :--- |
| **Prompting & Few-Shot** | Task framing, output schemas, rapid iteration | Consumes context window; brittle on complex domain style |
| **RAG (Retrieval)** | Fresh facts, citations, access-controlled customer docs | Cannot fix consistent formatting, tone, or latency from huge prompts |
| **Fine-Tuning (SFT / LoRA / DPO)** | Consistent tone/format, specialized tool syntax, domain reasoning, latency/cost compression | Goes stale on volatile facts; risks **catastrophic forgetting** |

> **FDE Rule of Thumb:** Use **RAG for what the model knows** (mutable facts) and **Fine-Tuning for how the model behaves** (style, structured outputs, specialized reasoning, or compressing a long system prompt into weights).

## 2. Instruction Tuning (SFT) & Dataset Hygiene

**Supervised Fine-Tuning (SFT)** adapts a base or instruct model on curated `(prompt, response)` pairs. Dataset quality dominates parameter count:
- **Schema Integrity:** Every example must have non-empty, well-formed fields.
- **Deduplication:** Duplicate `(prompt, response)` pairs over-weight specific phrasings and waste steps.
- **Eval Leakage Prevention:** Any overlap between training prompts and held-out evaluation prompts invalidates your quality gate.
- **Token Length Caps:** Unbounded sequences cause OOM spikes or silent truncation of the target response.

## 3. Parameter-Efficient Fine-Tuning: LoRA, QLoRA & Prefix Tuning

Full-parameter fine-tuning updates every weight $W$ and stores optimizer states (e.g., AdamW) for all parameters—requiring massive multi-GPU clusters.

- **LoRA (Low-Rank Adaptation):** Freezes the pretrained weight matrix $W \in \mathbb{R}^{d_{\text{out}} \times d_{\text{in}}}$ and injects a trainable low-rank residual $B A$, where $B \in \mathbb{R}^{d_{\text{out}} \times r}$, $A \in \mathbb{R}^{r \times d_{\text{in}}}$, and $r \ll \min(d_{\text{in}}, d_{\text{out}})$. At inference or merge time:
  $$W' = W + \frac{\alpha}{r} B A$$
  Trainable parameters per adapted matrix drop from $d_{\text{out}} \cdot d_{\text{in}}$ to $r \cdot (d_{\text{in}} + d_{\text{out}})$.
- **QLoRA:** Quantizes the *frozen* base weights to 4-bit (NF4) while keeping the LoRA adapters, gradients, and optimizer states in higher precision (BF16/FP16/FP32). This shrinks base model VRAM by ~4x, enabling 7B–70B adaptation on single-node GPUs.
- **Prefix Tuning:** Freezes all transformer weights and prepends trainable continuous key/value vectors ("virtual tokens") to attention layers. It uses even fewer parameters than LoRA, though it consumes a small slice of effective sequence length and is typically less expressive on complex reasoning shifts.

## 4. Knowledge Distillation

When a frontier teacher model (e.g., 70B+ or proprietary API) hits quality targets but fails latency or unit-economics budgets, **Knowledge Distillation** trains a smaller **student SLM** (e.g., 3B–8B) on teacher-generated traces, rationales, or logits. A production distillation gate checks both:
1. **Quality Retention:** Does the student retain $\ge 90\%$ of teacher eval accuracy?
2. **Cost & Latency Gain:** Does the student achieve substantial cost savings and speedup?

## 5. Continual Learning & Catastrophic Forgetting

Adapting a model narrowly on one customer domain can erode general instruction following, math, or coding abilities—known as **catastrophic forgetting**. Production teams mitigate this by:
- Mixing a **general replay buffer** (5–20% general instruction data) into domain batches.
- Using low-rank adapters (LoRA) with conservative learning rates and early stopping.
- Running a **forgetting regression gate** across general benchmarks (e.g., MMLU, GSM8K, HumanEval, IFEval) before promoting any checkpoint.

## 6. Alignment: RLHF vs. DPO

SFT teaches a model *what* a good answer looks like, but not *which* of two plausible answers is preferred (conciseness, safety boundaries, citation discipline).
- **RLHF (PPO):** Trains a separate **Reward Model** on human comparisons, then optimizes the policy with Proximal Policy Optimization (PPO). Effective, but complex and memory-heavy (policy, reference, reward, and critic models).
- **DPO (Direct Preference Optimization):** Eliminates the explicit reward model and PPO loop. Using `(prompt, chosen, rejected)` triples, DPO directly optimizes the policy relative to a frozen reference policy via a closed-form classification-style loss. It requires strict preference hygiene: `chosen` and `rejected` must never be identical.
