from pathlib import Path

import pytest
from fastapi import HTTPException
from hardening import (
    BlockedTargetError,
    CallerContext,
    ToolPayload,
    authenticate_account,
    get_tenant_record,
    hash_secret,
    resolve_confined_path,
    validate_outbound_url,
    verify_secret,
)
from pydantic import ValidationError


def test_scrypt_hash_verify_and_timing_parity(monkeypatch: pytest.MonkeyPatch) -> None:
    stored = hash_secret("correct-horse-battery")
    assert stored.startswith("scrypt$16384$8$1$")
    assert verify_secret("correct-horse-battery", stored)
    assert not verify_secret("wrong-password", stored)
    assert not verify_secret("anything", "bad$hash")

    dummy = hash_secret("dummy-sentinel-secret")
    scrypt_calls = 0
    real_scrypt = __import__("hashlib").scrypt

    def tracked_scrypt(*args, **kwargs):
        nonlocal scrypt_calls
        scrypt_calls += 1
        return real_scrypt(*args, **kwargs)

    monkeypatch.setattr("hardening.hashlib.scrypt", tracked_scrypt)
    assert not authenticate_account("missing-user", "secret-123", {"alice": stored}, dummy)
    assert scrypt_calls == 1


def test_extra_forbid_and_bola_404_isolation() -> None:
    with pytest.raises(ValidationError):
        ToolPayload(action="read", resource_id="rec-1", tenant_id="tenant-b")  # type: ignore[call-arg]

    records = {
        "rec-1": {"tenant_id": "tenant-a", "owner_id": "alice", "data": "secret-a"},
        "rec-2": {"tenant_id": "tenant-b", "owner_id": "bob", "data": "secret-b"},
    }
    alice = CallerContext(tenant_id="tenant-a", user_id="alice")
    bob = CallerContext(tenant_id="tenant-a", user_id="bob")

    own = get_tenant_record(records, "rec-1", alice)
    assert own.data == "secret-a"

    with pytest.raises(HTTPException) as exc_cross:
        get_tenant_record(records, "rec-2", alice)
    assert exc_cross.value.status_code == 404

    with pytest.raises(HTTPException) as exc_same_tenant_other_user:
        get_tenant_record(records, "rec-1", bob)
    assert exc_same_tenant_other_user.value.status_code == 404


def test_ssrf_guard_blocks_metadata_and_ipv4_mapped_ipv6() -> None:
    ok = validate_outbound_url(
        "https://api.example.com/v1/status",
        lambda host: ["93.184.216.34"],
    )
    assert ok.host == "api.example.com"
    assert ok.port == 443
    assert ok.resolved_ips == ("93.184.216.34",)

    for bad_url, resolved in [
        ("http://api.example.com/status", ["93.184.216.34"]),
        ("https://user:pass@api.example.com/", ["93.184.216.34"]),
        ("https://meta.attacker.test/latest", ["169.254.169.254"]),
        ("https://v6meta.attacker.test/latest", ["::ffff:169.254.169.254"]),
        ("https://loop.attacker.test/", ["127.0.0.1"]),
    ]:
        with pytest.raises(BlockedTargetError):
            validate_outbound_url(bad_url, lambda _h, r=resolved: r)


def test_path_confinement_blocks_traversal_symlinks_and_null_bytes(tmp_path: Path) -> None:
    base = tmp_path / "vault"
    base.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("top-secret", encoding="utf-8")
    link = base / "escape.txt"
    link.symlink_to(outside)

    safe = resolve_confined_path(base, "reports/q1.json")
    assert safe == (base / "reports" / "q1.json").resolve()

    for bad in ("../secret.txt", "/etc/passwd", "bad\x00.txt", "run.sh", "escape.txt"):
        with pytest.raises(ValueError):
            resolve_confined_path(base, bad)
