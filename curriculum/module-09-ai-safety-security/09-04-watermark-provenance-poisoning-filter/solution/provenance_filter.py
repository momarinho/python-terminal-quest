from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass

_SENTINEL = "\ufeff"
_ZERO_BIT = "\u200b"
_ONE_BIT = "\u200c"
_WATERMARK_RE = re.compile(r"\ufeff([\u200b\u200c]+)\ufeff")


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


def _compute_hmac(doc_id: str, source: str, content_sha256: str, secret_key: bytes) -> str:
    payload = f"{doc_id}|{source}|{content_sha256}".encode()
    return hmac.new(secret_key, payload, hashlib.sha256).hexdigest()


def sign_document(doc_id: str, content: str, source: str, secret_key: bytes) -> ProvenanceRecord:
    """Compute SHA-256 content hash and HMAC-SHA256 signature."""
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    signature = _compute_hmac(doc_id, source, content_hash, secret_key)
    return ProvenanceRecord(
        doc_id=doc_id,
        source=source,
        content_sha256=content_hash,
        signature=signature,
    )


def verify_provenance(record: ProvenanceRecord, content: str, secret_key: bytes) -> bool:
    """Verify SHA-256 content hash and HMAC-SHA256 signature using hmac.compare_digest."""
    actual_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(actual_hash, record.content_sha256):
        return False
    expected_sig = _compute_hmac(record.doc_id, record.source, actual_hash, secret_key)
    return hmac.compare_digest(expected_sig, record.signature)


def embed_watermark(text: str, marker: str) -> str:
    """Embed a UTF-8 marker using zero-width bits wrapped in \\ufeff."""
    bits = "".join(f"{byte:08b}" for byte in marker.encode("utf-8"))
    encoded = "".join(_ONE_BIT if bit == "1" else _ZERO_BIT for bit in bits)
    return f"{text}{_SENTINEL}{encoded}{_SENTINEL}"


def extract_watermark(text: str) -> str | None:
    """Extract and decode zero-width watermark wrapped in \\ufeff."""
    match = _WATERMARK_RE.search(text)
    if match is None:
        return None
    raw_bits = match.group(1)
    if not raw_bits or len(raw_bits) % 8 != 0:
        return None
    bit_str = "".join("1" if ch == _ONE_BIT else "0" for ch in raw_bits)
    data = bytes(int(bit_str[i : i + 8], 2) for i in range(0, len(bit_str), 8))
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def filter_ingestion_batch(
    docs: list[IngestDocument],
    secret_key: bytes,
    policy: IngestionPolicy | None = None,
) -> IngestionReport:
    """Filter customer ingestion batch for poisoning, tampering, and anomalies."""
    active_policy = policy or IngestionPolicy()
    accepted: list[IngestDocument] = []
    rejected: list[RejectedDocument] = []
    seen_normalized: set[str] = set()

    for doc in docs:
        if doc.source not in active_policy.trusted_sources:
            rejected.append(RejectedDocument(doc_id=doc.doc_id, reason="UNTRUSTED_SOURCE"))
            continue

        if active_policy.require_valid_provenance:
            prov = doc.provenance
            if (
                prov is None
                or prov.doc_id != doc.doc_id
                or prov.source != doc.source
                or not verify_provenance(prov, doc.content, secret_key)
            ):
                rejected.append(RejectedDocument(doc_id=doc.doc_id, reason="INVALID_PROVENANCE"))
                continue

        stripped_len = len(doc.content.strip())
        if stripped_len < active_policy.min_char_length or len(doc.content) > active_policy.max_char_length:
            rejected.append(RejectedDocument(doc_id=doc.doc_id, reason="ANOMALOUS_LENGTH"))
            continue

        lowered = doc.content.lower()
        if any(pat.lower() in lowered for pat in active_policy.trigger_patterns):
            rejected.append(RejectedDocument(doc_id=doc.doc_id, reason="POISON_TRIGGER_DETECTED"))
            continue

        words = lowered.split()
        if len(words) >= 10:
            rep_ratio = 1.0 - (len(set(words)) / len(words))
            if rep_ratio > active_policy.max_repetition_ratio:
                rejected.append(RejectedDocument(doc_id=doc.doc_id, reason="REPETITION_ANOMALY"))
                continue

        normalized_content = " ".join(words)
        if normalized_content in seen_normalized:
            rejected.append(RejectedDocument(doc_id=doc.doc_id, reason="DUPLICATE_CONTENT"))
            continue

        seen_normalized.add(normalized_content)
        accepted.append(doc)

    return IngestionReport(accepted=tuple(accepted), rejected=tuple(rejected))
