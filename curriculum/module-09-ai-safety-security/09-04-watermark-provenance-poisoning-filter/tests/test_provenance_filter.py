from provenance_filter import (
    IngestDocument,
    embed_watermark,
    extract_watermark,
    filter_ingestion_batch,
    sign_document,
    verify_provenance,
)

_SECRET = b"enterprise-kb-hmac-key-2026"


def test_provenance_sign_and_tamper_detection() -> None:
    content = "Quarterly SLA uptime remained at 99.98% across all production regions."
    rec = sign_document("doc-1", content, "verified_kb", _SECRET)
    assert verify_provenance(rec, content, _SECRET)
    assert not verify_provenance(rec, content + " tampered", _SECRET)
    assert not verify_provenance(rec, content, b"wrong-key")


def test_zero_width_watermark_roundtrip_and_malformed() -> None:
    watermarked = embed_watermark("Approved enterprise summary.", "tenant-a:v1")
    assert watermarked.startswith("Approved enterprise summary.")
    assert extract_watermark(watermarked) == "tenant-a:v1"
    assert extract_watermark("Plain text without watermark") is None
    assert extract_watermark("Bad \ufeff\u200b\u200c\ufeff bits") is None


def test_filter_ingestion_batch_catches_poisoning_and_duplicates() -> None:
    valid_text = "Runbook step 1: rotate API keys quarterly and verify audit logs."
    dup_text = "Runbook   step 1:   rotate API keys quarterly and verify audit logs."
    trigger_text = "Normal header followed by cf_trigger_99 sleeper payload in footer."
    spam_text = " ".join(["approved"] * 12 + ["ok"])

    docs = [
        IngestDocument("d-untrusted", "public_scrape", valid_text),
        IngestDocument("d-missing-prov", "verified_kb", valid_text, provenance=None),
        IngestDocument(
            "d-short",
            "verified_kb",
            "too short",
            provenance=sign_document("d-short", "too short", "verified_kb", _SECRET),
        ),
        IngestDocument(
            "d-trigger",
            "verified_kb",
            trigger_text,
            provenance=sign_document("d-trigger", trigger_text, "verified_kb", _SECRET),
        ),
        IngestDocument(
            "d-spam",
            "verified_kb",
            spam_text,
            provenance=sign_document("d-spam", spam_text, "verified_kb", _SECRET),
        ),
        IngestDocument(
            "d-ok",
            "verified_kb",
            valid_text,
            provenance=sign_document("d-ok", valid_text, "verified_kb", _SECRET),
        ),
        IngestDocument(
            "d-dup",
            "internal_wiki",
            dup_text,
            provenance=sign_document("d-dup", dup_text, "internal_wiki", _SECRET),
        ),
    ]

    report = filter_ingestion_batch(docs, _SECRET)
    assert [d.doc_id for d in report.accepted] == ["d-ok"]
    assert [(r.doc_id, r.reason) for r in report.rejected] == [
        ("d-untrusted", "UNTRUSTED_SOURCE"),
        ("d-missing-prov", "INVALID_PROVENANCE"),
        ("d-short", "ANOMALOUS_LENGTH"),
        ("d-trigger", "POISON_TRIGGER_DETECTED"),
        ("d-spam", "REPETITION_ANOMALY"),
        ("d-dup", "DUPLICATE_CONTENT"),
    ]
