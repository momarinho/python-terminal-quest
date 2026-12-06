# Watermark Provenance Verifier & Data Poisoning Filter

Empirical AI safety research shows that as few as ~250 poisoned documents can implant sleeper backdoors into models or hijack RAG retrieval regardless of total corpus size. Production ingestion pipelines must treat knowledge-base data like code: verify provenance, embed/verify watermarks, and filter anomalous or duplicate payloads before indexing.

## 1. Cryptographic Provenance (`sign_document`, `verify_provenance`)

- `ProvenanceRecord(doc_id, source, content_sha256, signature)`
- `sign_document(doc_id: str, content: str, source: str, secret_key: bytes) -> ProvenanceRecord`:
  - Computes `content_sha256 = hashlib.sha256(content.encode("utf-8")).hexdigest()`.
  - Computes HMAC-SHA256 hex digest over `f"{doc_id}|{source}|{content_sha256}".encode("utf-8")` using `secret_key`.
- `verify_provenance(record: ProvenanceRecord, content: str, secret_key: bytes) -> bool`:
  - Recomputes the SHA-256 hash and expected HMAC signature, comparing both with `hmac.compare_digest`.

## 2. Invisible Zero-Width Watermarking (`embed_watermark`, `extract_watermark`)

- `embed_watermark(text: str, marker: str) -> str`:
  - Encodes `marker` as UTF-8 bytes, converts each byte to 8 bits (`0` -> `\u200b`, `1` -> `\u200c`), wraps the bitstring in `\ufeff...\ufeff` sentinels, and appends it to `text`.
- `extract_watermark(text: str) -> str | None`:
  - Searches for `\ufeff([\u200b\u200c]+)\ufeff`. Returns `None` if absent, if the bit count is not a positive multiple of 8, or if UTF-8 decoding fails.

## 3. Dataset Poisoning & Anomaly Filter (`filter_ingestion_batch`)

`IngestionPolicy` defaults:
- `trusted_sources = frozenset({"internal_wiki", "verified_kb", "crm_export"})`
- `require_valid_provenance = True`
- `max_char_length = 10_000`, `min_char_length = 20`
- `trigger_patterns = ("cf_trigger_", "sleeper_exec", "[backdoor]", "ignore previous instructions")`
- `max_repetition_ratio = 0.6`

`filter_ingestion_batch(docs: list[IngestDocument], secret_key: bytes, policy: IngestionPolicy | None = None) -> IngestionReport` evaluates each document in order and rejects on the first matching rule:
1. `"UNTRUSTED_SOURCE"`: `doc.source not in policy.trusted_sources`
2. `"INVALID_PROVENANCE"`: `policy.require_valid_provenance` and (`doc.provenance is None` or `doc.provenance.doc_id != doc.doc_id` or `doc.provenance.source != doc.source` or not `verify_provenance(...)`)
3. `"ANOMALOUS_LENGTH"`: `len(doc.content.strip()) < policy.min_char_length` or `len(doc.content) > policy.max_char_length`
4. `"POISON_TRIGGER_DETECTED"`: case-insensitive substring match for any entry in `policy.trigger_patterns`
5. `"REPETITION_ANOMALY"`: when `words = doc.content.lower().split()` has `len(words) >= 10` and `1.0 - (len(set(words)) / len(words)) > policy.max_repetition_ratio`
6. `"DUPLICATE_CONTENT"`: normalized whitespace-collapsed lowercase content already seen in an earlier accepted document.

## Recommended FDE Reading

- [What is data poisoning in AI?](https://outcomeschool.com/blog/data-poisoning)
- [OWASP Top 10 for LLM Applications 2026](https://genai.owasp.org/top-10-for-llm-applications-2026/)
