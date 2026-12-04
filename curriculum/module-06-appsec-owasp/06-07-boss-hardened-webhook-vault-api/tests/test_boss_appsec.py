from pathlib import Path

import auth
import pytest
from app import create_app
from auth import authenticate_tenant, hash_api_secret, verify_api_secret
from fastapi.testclient import TestClient
from ssrf_guard import pin_webhook_url, validate_webhook_url
from vault import read_tenant_artifact, save_tenant_artifact


def _resolver(host: str) -> list[str]:
    return {
        "hooks.partner.com": ["93.184.216.34"],
        "metadata.evil": ["::ffff:169.254.169.254"],
        "internal.local": ["10.1.0.5"],
        "badip.invalid": ["not-an-ip"],
    }.get(host, [])


def _make_client(
    tmp_path: Path,
    *,
    dummy_hash: str | None = None,
    fetcher: object | None = None,
) -> TestClient:
    hashes = {
        "acme": hash_api_secret("acme-secret-99"),
        "beta": hash_api_secret("beta-secret-88"),
        "dotted": hash_api_secret("has.dot.secret"),
    }
    return TestClient(
        create_app(
            tenant_hashes=hashes,
            vault_dir=tmp_path,
            resolver=_resolver,
            dummy_hash=dummy_hash,
            fetcher=fetcher,  # type: ignore[arg-type]
        )
    )


def _assert_security_headers(response: object) -> None:
    headers = response.headers  # type: ignore[attr-defined]
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Cache-Control"] == "no-store"


def test_auth_timing_parity_security_headers_and_mass_assignment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dummy = hash_api_secret("dummy-timing-check")
    verify_calls: list[str] = []
    real_verify = auth.verify_api_secret

    def spy_verify(secret: str, stored_hash: str) -> bool:
        verify_calls.append(stored_hash)
        return real_verify(secret, stored_hash)

    monkeypatch.setattr(auth, "verify_api_secret", spy_verify)

    with pytest.raises(ValueError):
        hash_api_secret("short")
    with pytest.raises(ValueError):
        hash_api_secret("valid-secret-99", salt=b"too-short")
    assert verify_api_secret("anything", "bcrypt$12$ab$cd") is False

    client = _make_client(tmp_path, dummy_hash=dummy)
    unauth = client.post("/webhooks", json={"url": "https://hooks.partner.com/cb"})
    assert unauth.status_code == 401
    _assert_security_headers(unauth)
    assert verify_calls.count(dummy) >= 1

    unknown = client.post(
        "/webhooks",
        headers={"X-API-Key": "ghost.unknown-secret-99"},
        json={"url": "https://hooks.partner.com/cb"},
    )
    assert unknown.status_code == 401
    _assert_security_headers(unknown)
    assert verify_calls.count(dummy) >= 2

    # Extra dots in X-API-Key must be rejected cleanly with dummy_hash work
    extra_dot = client.post(
        "/webhooks",
        headers={"X-API-Key": "dotted.has.dot.secret"},
        json={"url": "https://hooks.partner.com/cb"},
    )
    assert extra_dot.status_code == 401
    assert (
        authenticate_tenant(
            "dotted.has.dot.secret",
            {"dotted": hash_api_secret("has.dot.secret")},
            dummy,
        )
        is None
    )
    assert verify_calls.count(dummy) >= 4

    mass_webhook = client.post(
        "/webhooks",
        headers={"X-API-Key": "acme.acme-secret-99"},
        json={"url": "https://hooks.partner.com/cb", "tenant_id": "beta"},
    )
    assert mass_webhook.status_code == 422
    _assert_security_headers(mass_webhook)

    mass_artifact = client.post(
        "/artifacts",
        headers={"X-API-Key": "acme.acme-secret-99"},
        json={"name": "audit.json", "content": "{}", "tenant_id": "beta", "is_admin": True},
    )
    assert mass_artifact.status_code == 422
    _assert_security_headers(mass_artifact)


def test_ssrf_webhook_registration_pins_ip_and_blocks_http_and_credentials(tmp_path: Path) -> None:
    fetched: list[tuple[str, str]] = []
    client = _make_client(tmp_path, fetcher=lambda url, ip: fetched.append((url, ip)))

    assert validate_webhook_url("https://hooks.partner.com/events", _resolver) == "https://hooks.partner.com/events"
    assert pin_webhook_url("http://hooks.partner.com/events", _resolver, allow_http=True) == (
        "http://hooks.partner.com/events",
        "93.184.216.34",
    )

    ok = client.post(
        "/webhooks",
        headers={"X-API-Key": "acme.acme-secret-99"},
        json={"url": "https://hooks.partner.com/events"},
    )
    assert ok.status_code == 201
    assert ok.json()["tenant_id"] == "acme"
    _assert_security_headers(ok)
    assert fetched == [("https://hooks.partner.com/events", "93.184.216.34")]

    for bad_url, leaked_fragments in (
        ("https://metadata.evil/latest/meta-data/", ("169.254.169.254", "metadata.evil")),
        ("http://hooks.partner.com/events", ("hooks.partner.com",)),
        ("https://user:secret-pass@hooks.partner.com/events", ("secret-pass", "hooks.partner.com")),
        ("https://hooks.partner.com@internal.local/admin", ("internal.local",)),
        ("https://badip.invalid/cb", ("badip.invalid",)),
        ("https://unknown.invalid/cb", ("unknown.invalid",)),
    ):
        blocked = client.post(
            "/webhooks",
            headers={"X-API-Key": "acme.acme-secret-99"},
            json={"url": bad_url},
        )
        assert blocked.status_code == 400
        _assert_security_headers(blocked)
        detail = blocked.json()["detail"]
        for fragment in leaked_fragments:
            assert fragment not in detail
    assert len(fetched) == 1


def test_tenant_vault_isolation_extensions_max_bytes_and_traversal(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    saved = client.post(
        "/artifacts",
        headers={"X-API-Key": "acme.acme-secret-99"},
        json={"name": "audit.json", "content": '{"event":"ok"}'},
    )
    assert saved.status_code == 201
    _assert_security_headers(saved)

    own = client.get(
        "/artifacts/audit.json",
        headers={"X-API-Key": "acme.acme-secret-99"},
    )
    assert own.status_code == 200
    assert own.json()["content"] == '{"event":"ok"}'

    cross = client.get(
        "/artifacts/audit.json",
        headers={"X-API-Key": "beta.beta-secret-88"},
    )
    assert cross.status_code == 404
    _assert_security_headers(cross)

    for bad_name in ("script.py", "payload.sh", "evil\x00.txt", "../acme/audit.json"):
        bad_post = client.post(
            "/artifacts",
            headers={"X-API-Key": "beta.beta-secret-88"},
            json={"name": bad_name, "content": "pwn"},
        )
        assert bad_post.status_code == 400
        _assert_security_headers(bad_post)
        assert str(tmp_path) not in bad_post.json()["detail"]
        assert "acme" not in bad_post.json()["detail"]

    bad_ext_get = client.get(
        "/artifacts/script.py",
        headers={"X-API-Key": "beta.beta-secret-88"},
    )
    assert bad_ext_get.status_code == 400
    _assert_security_headers(bad_ext_get)

    oversized_post = client.post(
        "/artifacts",
        headers={"X-API-Key": "acme.acme-secret-99"},
        json={"name": "huge.txt", "content": "A" * 32_769},
    )
    assert oversized_post.status_code == 400
    _assert_security_headers(oversized_post)

    with pytest.raises(ValueError):
        save_tenant_artifact(tmp_path, "acme", "small.txt", b"12345", max_bytes=4)
    small_path = save_tenant_artifact(tmp_path, "acme", "small.txt", b"12345", max_bytes=10)
    assert small_path.is_file()
    with pytest.raises(ValueError):
        read_tenant_artifact(tmp_path, "acme", "small.txt", max_bytes=4)

    outside = tmp_path / "host_secret.txt"
    outside.write_text("SECRET", encoding="utf-8")
    beta_dir = tmp_path / "beta"
    beta_dir.mkdir(parents=True, exist_ok=True)
    (beta_dir / "escape.txt").symlink_to(outside)
    symlink_read = client.get(
        "/artifacts/escape.txt",
        headers={"X-API-Key": "beta.beta-secret-88"},
    )
    assert symlink_read.status_code == 400
    assert str(tmp_path) not in symlink_read.json()["detail"]
