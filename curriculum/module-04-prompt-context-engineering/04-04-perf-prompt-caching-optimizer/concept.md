# Perf Budget: Prompt Caching Prefix Optimizer

LLM providers discount **cached prefix tokens** by up to 90% when consecutive requests share an identical leading token prefix. However, prefix caches are brittle: a single volatile token at the start of the prompt invalidates the entire remaining KV cache.

---

## 1. Why the Starter Pipeline Hits 0% Cache Rate

The starter `build_prompt_messages` commits three classic cache-busting mistakes:
1. **Volatile metadata at index 0**: `timestamp_iso` and `request_id` are placed at the top of the `system` message.
2. **Uncanonicalized tool schemas**: `tools` are serialized in caller order without sorting by `name` or sorting JSON keys (`sort_keys=True`), so equivalent tool lists produce different token sequences.
3. **Per-request `user_tier` inside the system prefix**: Changing `user_tier` mid-prefix invalidates all trailing instructions and few-shot examples.

---

## 2. Target Contract (`prompt_cache_optimizer.py`)

- `canonicalize_tools(tools: Sequence[dict[str, Any]]) -> str`:
  Sort `tools` deterministically by `tool.get("name", "")` and serialize with `json.dumps(..., sort_keys=True, separators=(",", ":"))`.
- `build_prompt_messages(req: PromptRequest) -> list[dict[str, str]]`:
  1. Emit a **purely static** `system` message containing `req.system_instructions`, `canonicalize_tools(req.tools)`, and `req.few_shot_examples`.
  2. Emit a trailing `user` message containing the volatile per-request metadata (`req.timestamp_iso`, `req.request_id`, `req.user_tier`) and `req.user_query`.
- `PrefixCacheSimulator` (provided) measures `cache_hit_rate` and `total_cost_usd` (`Decimal`) across a request batch. Your optimized layout must achieve `cache_hit_rate >= 0.80` and stay within the cost budget.
