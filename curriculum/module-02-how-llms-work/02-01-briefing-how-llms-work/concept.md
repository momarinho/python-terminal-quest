# How LLMs Work Under the Hood

Large Language Models (LLMs) are **autoregressive generative models** built on the **Transformer** architecture. Understanding their mechanics—from subword tokenization to self-attention and decoding—explains both why they feel magical and why they fail in predictable ways in production.

---

## 1. Generative AI, Pretraining & Autoregression

Unlike discriminative classifiers that map inputs to a fixed set of labels, **generative AI** models learn the probability distribution of sequences and sample new outputs token by token.

During **pretraining**, a model ingests trillions of tokens of text and code with a deceptively simple objective: **next-token prediction**:

$$P(x_1, x_2, \dots, x_T) = \prod_{t=1}^{T} P(x_t \mid x_1, \dots, x_{t-1})$$

By minimizing cross-entropy loss over massive corpora, the model absorbs syntax, world facts, reasoning patterns, and programming idioms into its weights. Later stages (supervised fine-tuning and preference alignment) shape *how* the model responds, while the underlying engine remains **autoregressive**: each newly generated token is appended to the prefix and fed back in to predict the next token.

---

## 2. Architecture Evolution: From RNNs to Modern Transformers

1. **RNNs & LSTMs (Pre-2017):** Processed tokens sequentially ($h_t = f(h_{t-1}, x_t)$). Sequential recurrence prevented parallel training across sequence positions and suffered from information bottlenecks over long ranges.
2. **The Original Transformer (2017):** Replaced recurrence with **Self-Attention**, enabling parallel computation across all tokens during training and direct $O(1)$-hop connections between any two positions.
3. **Decoder-Only Scaling (GPT-style):** Dropped the encoder-decoder split in favor of a unified causal decoder stack, where every token attends only to itself and earlier tokens (`j <= i`).
4. **Modern Efficiency Upgrades:**
   - **RoPE (Rotary Position Embeddings):** Encodes relative token distances directly in Query/Key rotations rather than fixed absolute position tables.
   - **GQA (Grouped-Query Attention):** Shares Key/Value heads across groups of Query heads, dramatically shrinking **KV-cache** memory during autoregressive decoding.
   - **MoE (Mixture of Experts):** Routes each token to a small subset of feed-forward expert networks, increasing total parameter capacity without paying full dense FLOPs per token.

---

## 3. Self-Attention & The Two Phases of Inference

In each Transformer layer, every token embedding is projected into **Query ($Q$)**, **Key ($K$)**, and **Value ($V$)** vectors:

$$\text{Attention}(Q, K, V) = \text{softmax}\left(\frac{QK^T}{\sqrt{d_k}} + M\right) V$$

- Dividing by $\sqrt{d_k}$ prevents dot products from growing so large that `softmax` saturates into near-zero gradients.
- The **causal mask $M$** sets future positions ($j > i$) to $-\infty$ so `softmax` assigns them zero weight.

Inference runs in two distinct regimes:
- **Prefill (Prompt Processing):** Computes $Q, K, V$ for all $N$ input tokens in parallel. Compute scales **$O(N^2)$** with prompt length.
- **Decode (Token Generation):** Generates one token per step, reusing cached $K$ and $V$ tensors (**KV cache**) so each step attends over past tokens without recomputing them. Memory bandwidth for reading the KV cache often dominates decode latency.

---

## 4. Context Window Limits, Lost in the Middle & Hallucination

- **Context Window Limits:** Every LLM has a hard token budget (`prompt_tokens + completion_tokens <= max_context`). Exceeding it forces truncation or errors, and token count depends on the **BPE tokenizer**—not character count.
- **Lost in the Middle:** Even within the nominal context window, attention is not uniform. Models exhibit a **U-shaped recall curve**: facts at the very beginning (primacy) and very end (recency) are recalled reliably, while facts buried in the middle of long prompts are frequently missed.
- **Token-Level Hallucination:** Because the model optimizes *plausible next-token probability* rather than querying a verified fact store, ambiguity or weak grounding causes it to emit fluent, high-confidence fabrications. Decoding parameters (`temperature`, `top-k`, `top-p`) and retrieval grounding control *how* and *whether* those probabilities surface, which you will build in the coding stages ahead.
