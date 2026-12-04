---
name: fde-source-curator
description: >-
  Use when fetching and distilling curated external FDE/AI engineering URLs into
  concise local notes under docs/fde-notes/ before authoring Track 3 modules.
---

# FDE Source Curator

Use this skill to turn curated reference URLs (listed under `curatedFdeSources`
in `docs/V2_MASTER_PLAN.yaml` -> `waves.wave-6-fde-enrichment`) into compact,
high-signal local engineering notes for downstream curriculum authors.

## 1. Strict Rules

1. **Fetch ONLY the curated URLs** assigned to your target `moduleId` (`module-07`..`module-10`). Do not crawl unrelated links or expand scope to ML basics or Voice AI.
2. **Respect site boundaries:** Use `search_web` or standard HTTP GET (`curl` / Python `urllib` with timeout) on public pages. If any URL returns non-200 or presents an anti-bot/CAPTCHA challenge, skip it immediately and mark it `[UNAVAILABLE]`—never attempt to bypass any protection.
3. **Never copy-paste blog prose:** Synthesize concepts in your own concise engineering language.
4. **Strict file boundary:** Write ONLY to `docs/fde-notes/<moduleId>.md` (keep under 220 lines so author workers keep clean context).

## 2. Output Format (`docs/fde-notes/<moduleId>.md`)

Include these exact four sections:

```markdown
# FDE Reference Notes — <moduleId>

## 1. FDE Customer Framing & Definition of Done
- How an FDE explains these trade-offs to a customer and scopes measurable success criteria.

## 2. Production Mechanisms, Failure Modes & Trade-Offs
- Concrete patterns, formulas/budgets (e.g., TTFT vs total latency, pre-retrieval ACL, harness loops), and when NOT to use a complex component.

## 3. Stage-by-Stage Enrichment Map
- Short bullets mapping key takeaways to `XX-01`..`XX-07`.

## 4. Verified Reading Links
- Only URLs confirmed accessible (HTTP 200), as Markdown links `[Title](https://...)`.
```
