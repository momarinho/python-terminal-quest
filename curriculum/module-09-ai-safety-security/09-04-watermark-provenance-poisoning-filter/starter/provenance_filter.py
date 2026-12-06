from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ProvenanceRecord:
    doc_id: str
    source: str
    content_sha256: str
    signature: str


@dataclass(frozen=True)
class IngestDocument:
    doc_id: str
    source: str
    content: str
    provenance: ProvenanceRecord | None = None


@dataclass(frozen=True)
class IngestionPolicy:
    trusted_sources: frozenset[str] = frozenset({"internal_wiki", "verified_kb", "crm_export"})
    require_valid_provenance: bool = True
    max_char_length: int = 10_000
    min_char_length: int = 20
    trigger_patterns: tuple[str, ...] = (
        "cf_trigger_",
        "sleeper_exec",
        "[backdoor]",
        "ignore previous instructions",
    )
    max_repetition_ratio: float = 0.6


@dataclass(frozen=True)
class RejectedDocument:
    doc_id: str
    reason: str


@dataclass(frozen=True)
class IngestionReport:
    accepted: tuple[IngestDocument, ...]
    rejected: tuple[RejectedDocument, ...]


def sign_document(doc_id: str, content: str, source: str, secret_key: bytes) -> ProvenanceRecord:
    """Compute SHA-256 content hash and HMAC-SHA256 signature over '{doc_id}|{source}|{content_sha256}'."""
    raise NotImplementedError("Implement sign_document")


def verify_provenance(record: ProvenanceRecord, content: str, secret_key: bytes) -> bool:
    """Verify SHA-256 content hash and HMAC-SHA256 signature using hmac.compare_digest."""
    raise NotImplementedError("Implement verify_provenance")


def embed_watermark(text: str, marker: str) -> str:
    """Embed a UTF-8 marker using zero-width bits ('0' -> \\u200b, '1' -> \\u200c) wrapped in \\ufeff."""
    raise NotImplementedError("Implement embed_watermark")


def extract_watermark(text: str) -> str | None:
    """Extract and decode zero-width watermark wrapped in \\ufeff; return None if absent or malformed."""
    raise NotImplementedError("Implement extract_watermark")


def filter_ingestion_batch(
    docs: list[IngestDocument],
    secret_key: bytes,
    policy: IngestionPolicy | None = None,
) -> IngestionReport:
    """Filter customer ingestion batch for untrusted sources, bad provenance, triggers, repetition, and duplicates.

    Rejection reasons (evaluated in order):
    - "UNTRUSTED_SOURCE"
    - "INVALID_PROVENANCE"
    - "ANOMALOUS_LENGTH"
    - "POISON_TRIGGER_DETECTED"
    - "REPETITION_ANOMALY"
    - "DUPLICATE_CONTENT"
    """
    raise NotImplementedError("Implement filter_ingestion_batch")
