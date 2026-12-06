from __future__ import annotations

from decimal import Decimal

from prompt_cache_optimizer import (
    PrefixCacheSimulator,
    PromptRequest,
    build_prompt_messages,
    canonicalize_tools,
)


def _sample_requests(count: int = 12) -> list[PromptRequest]:
    base_instructions = (
        "You are an enterprise customer operations assistant. Follow strict JSON output "
        "contracts, never fabricate ticket IDs, verify tenant entitlements before quoting SLAs, "
        "escalate security incidents immediately, and keep responses concise and accurate. "
        "Always cite policy sections when referencing refund or outage credits. "
        "Do not leak internal runbook names or customer PII in summaries."
    )
    examples = [
        "Input: Invoice double-charged on card 4242. Output: category=billing severity=high action=refund_review",
        "Input: SSO SAML metadata expired for org. Output: category=auth severity=critical action=page_oncall",
        "Input: Need CSV export of monthly usage. Output: category=reporting severity=low action=send_guide",
        "Input: Webhook retries failing with 502. Output: category=integrations severity=high action=check_egress",
        "Input: Seat count mismatch after renewal. Output: category=billing severity=medium action=sync_seats",
    ]
    tool_a = {"name": "lookup_ticket", "parameters": {"ticket_id": "string", "include_logs": "boolean"}}
    tool_b = {"name": "escalate_oncall", "parameters": {"severity": "string", "team": "string"}}

    requests: list[PromptRequest] = []
    for i in range(count):
        # Alternate tool list order and dict key order to simulate unstable callers
        if i % 2 == 0:
            tools = [tool_a, tool_b]
        else:
            tools = [
                {"parameters": {"team": "string", "severity": "string"}, "name": "escalate_oncall"},
                {"parameters": {"include_logs": "boolean", "ticket_id": "string"}, "name": "lookup_ticket"},
            ]
        requests.append(
            PromptRequest(
                request_id=f"req-{i:04d}",
                timestamp_iso=f"2026-12-06T12:{i:02d}:00Z",
                user_tier="enterprise" if i % 3 == 0 else "pro",
                system_instructions=base_instructions,
                tools=tools,
                few_shot_examples=examples,
                user_query=f"Check ticket T-{100 + i} status",
            )
        )
    return requests


def test_canonicalize_tools_is_order_invariant() -> None:
    t1 = [{"name": "b", "args": {"z": 1, "a": 2}}, {"name": "a", "args": {"k": 1}}]
    t2 = [{"args": {"k": 1}, "name": "a"}, {"args": {"a": 2, "z": 1}, "name": "b"}]
    assert canonicalize_tools(t1) == canonicalize_tools(t2)


def test_prefix_cache_hit_rate_and_cost_budget() -> None:
    requests = _sample_requests(12)
    batches = [build_prompt_messages(r) for r in requests]
    metrics = PrefixCacheSimulator(min_prefix_tokens=8).evaluate(batches)

    assert metrics.cache_hit_rate >= 0.80, f"Expected >=0.80 hit rate, got {metrics.cache_hit_rate:.3f}"
    # Uncached cost for ~1400 tokens would be ~$0.0042; with >=80% cache hit it stays well below $0.0018
    assert metrics.total_cost_usd <= Decimal("0.001800")

    # Verify volatile fields are still preserved in the user tail
    assert "2026-12-06T12:03:00Z" in batches[3][-1]["content"]
    assert "req-0003" in batches[3][-1]["content"]
    assert "Check ticket T-103 status" in batches[3][-1]["content"]
