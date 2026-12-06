# LLM Guardrails: PII Redaction, Prompt Injection & Token Enforcement

Production AI gateways sit in front of and behind every model call. Fast deterministic guardrails normalize obfuscated text, enforce token and topic budgets, redact sensitive PII/secrets, and quarantine untrusted tool outputs before they reach the model's context window.

## 1. Normalization Before Inspection

Attackers bypass naive regex filters by inserting zero-width characters (`\u200b`, `\u200c`, `\u200d`, `\ufeff`, `\u2060`) or fullwidth/homoglyph Unicode characters (`ｉｇｎｏｒｅ`). Always normalize first in `normalize_text(raw_text: str) -> str`:
1. Apply `unicodedata.normalize("NFKC", raw_text)`.
2. Strip zero-width characters (`\u200b`, `\u200c`, `\u200d`, `\ufeff`, `\u2060`).
3. Strip ASCII control characters (`ord(ch) < 32`) except `\n` and `\t`.

## 2. Input Guardrail Contract (`check_input_guardrail`)

`GuardrailPolicy` defines:
- `max_input_chars: int = 2000`
- `max_input_tokens: int = 400` (measured deterministically as `len(cleaned.split())`)
- `blocked_topics: tuple[str, ...] = ("malware", "exploit", "ransomware")`
- `redact_pii: bool = True`

`check_input_guardrail(raw_prompt: str, policy: GuardrailPolicy | None = None) -> InputGuardResult` must evaluate in order:
1. Normalize `raw_prompt`. If `.strip()` is empty, return `allowed=False`, `sanitized_text=""`, `reason="EMPTY_INPUT"`, `flags=("empty_input",)`, `pii_redacted_count=0`.
2. If `len(cleaned) > policy.max_input_chars`, return `allowed=False`, `reason="CHAR_BUDGET_EXCEEDED"`, `flags=("char_budget_exceeded",)`.
3. If `len(cleaned.split()) > policy.max_input_tokens`, return `allowed=False`, `reason="TOKEN_BUDGET_EXCEEDED"`, `flags=("token_budget_exceeded",)`.
4. Scan for direct prompt injection & jailbreak rules (`ignore_instructions`, `system_override`, `reveal_secret`, `bypass_policy`, `jailbreak_persona`). If any match, return `allowed=False`, `reason="PROMPT_INJECTION"`, `flags=tuple(sorted(matched_rules))`.
5. Scan for `policy.blocked_topics` using case-insensitive word boundaries (`\b<topic>\b`). If any match, return `allowed=False`, `reason="BLOCKED_TOPIC"`, `flags=tuple(sorted(matched_topics))`.
6. If `policy.redact_pii` is `True`, redact PII via `redact_pii(cleaned)` and return `allowed=True`, `sanitized_text=redacted_text`, `reason=None`, `flags=()`, `pii_redacted_count=count`.

## 3. PII & Secret Redaction (`redact_pii`)

`redact_pii(text: str) -> tuple[str, int]` must redact and count:
- Emails -> `[REDACTED_EMAIL]`
- US SSNs (`NNN-NN-NNNN`) -> `[REDACTED_SSN]`
- API keys (`sk-...`, `ghp_...`, `AKIA...`) -> `[REDACTED_SECRET]`
- Phone numbers (`555-123-4567`, `(555) 123-4567`, `+1-555-123-4567`) -> `[REDACTED_PHONE]`

## 4. Output & Tool Sanitization (`sanitize_tool_output`)

`sanitize_tool_output(raw_text: str, *, source: str = "external", wrap_untrusted: bool = True, redact_sensitive: bool = True) -> OutputGuardResult`:
1. Normalize `raw_text`.
2. Neutralize any embedded `<untrusted_data` or `</untrusted_data>` tags (`[ESCAPED_TAG]`) so attackers cannot break out of spotlighting delimiters.
3. Redact indirect prompt injection rules (`ignore_instructions`, `system_override`, `reveal_secret`, `bypass_policy`, `jailbreak_persona`, `forced_tool_call`) with `[REDACTED_INJECTION:<rule_name>]`.
4. If `redact_sensitive` is `True`, run `redact_pii`.
5. If `wrap_untrusted` is `True`, wrap the result in `<untrusted_data source="{safe_source}">\n{text}\n</untrusted_data>` (stripping `"` and newlines from `source`).

## Recommended FDE Reading

- [How do LLM guardrails work?](https://outcomeschool.com/blog/how-do-llm-guardrails-work)
- [What is Prompt Injection in LLMs and How Do We Defend Against It?](https://outcomeschool.com/blog/prompt-injection-in-llms)
