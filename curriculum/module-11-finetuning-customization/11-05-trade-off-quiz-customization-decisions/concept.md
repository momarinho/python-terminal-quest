# FDE Decision Discipline: Fine-Tuning Trade-Offs

Knowing **when not to fine-tune** saves more engineering months than knowing how to configure a trainer. This stage tests your architectural judgment across real customer constraints.

## The FDE Customization Decision Matrix

1. **Volatile Facts vs. Stable Behavior**
   - If the customer's gap is *missing or changing facts* (pricing, policies, inventory), use **RAG**. Weights are a terrible database.
   - If the customer has *few examples* (< 100) or hasn't iterated on prompts/few-shot examples yet, exhaust **Prompting + Few-Shot** first.

2. **LoRA vs. QLoRA vs. Distillation**
   - **LoRA (16-bit base):** Best when you have ample GPU VRAM (e.g., A100/H100) and want maximum adapter fidelity without quantization overhead.
   - **QLoRA (4-bit base + 16-bit adapters):** Best when fitting 7B–70B adaptation onto constrained single-GPU budgets (e.g., 24GB L4/3090/4090).
   - **Knowledge Distillation:** Best when a large teacher meets quality, but serving latency/cost requires a smaller student SLM (e.g., 70B teacher -> 8B/3B student).

3. **SFT vs. DPO**
   - **SFT** teaches *capability and format* from `(prompt, response)` demonstrations.
   - **DPO** refines *preference boundaries* (conciseness, tone, refusal discipline) from `(prompt, chosen, rejected)` pairs on top of an SFT checkpoint—without PPO's reward-model complexity.

4. **Guarding Against Catastrophic Forgetting**
   - Always pair domain fine-tuning with a **general replay mix** (10–20% general instruction data), conservative LoRA rank/learning rates, and a **post-training forgetting gate** on general benchmarks.
