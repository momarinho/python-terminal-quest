from pathlib import Path

from app import create_app
from auth import hash_api_secret
from fastapi.testclient import TestClient


def _resolver(host: str) -> list[str]:
    return {
        "hooks.partner.com": ["93.184.216.34"],
        "metadata.evil": ["::ffff:169.254.169.254"],
        "internal.local": ["10.1.0.5"],
    }.get(host, [])


def _make_client(tmp_path: Path) -> TestClient:
    hashes = {
        "acme": hash_api_secret("acme-secret-99"),
        "beta": hash_api_secret("beta-secret-88"),
    }
    return TestClient(
        create_app(tenant_hashes=hashes, vault_dir=tmp_path, resolver=_resolver)
    )


def test_auth_security_headers_and_mass_assignment(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    unauth = client.post("/webhooks", json={"url": "https://hooks.partner.com/cb"})
    assert unauth.status_code == 401
    assert unauth.headers["X-Content-Type-Options"] == "nosniff"
    assert unauth.headers["X-Frame-Options"] == "DENY"
    assert unauth.headers["Cache-Control"] == "no-store"

    mass = client.post(
        "/webhooks",
        headers={"X-API-Key": "acme.acme-secret-99"},
        json={"url": "https://hooks.partner.com/cb", "tenant_id": "beta"},
    )
    assert mass.status_code == 422


def test_ssrf_webhook_registration(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    ok = client.post(
        "/webhooks",
        headers={"X-API-Key": "acme.acme-secret-99"},
        json={"url": "https://hooks.partner.com/events"},
    )
    assert ok.status_code == 201
    assert ok.json()["tenant_id"] == "acme"
    assert ok.headers["X-Content-Type-Options"] == "nosniff"
    assert ok.headers["X-Frame-Options"] == "DENY"
    assert ok.headers["Cache-Control"] == "no-store"

    blocked = client.post(
        "/webhooks",
        headers={"X-API-Key": "acme.acme-secret-99"},
        json={"url": "https://metadata.evil/latest/meta-data/"},
    )
    assert blocked.status_code == 400


def test_tenant_vault_isolation_and_traversal(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    saved = client.post(
        "/artifacts",
        headers={"X-API-Key": "acme.acme-secret-99"},
        json={"name": "audit.json", "content": '{"event":"ok"}'},
    )
    assert saved.status_code == 201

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

    traversal = client.post(
        "/artifacts",
        headers={"X-API-Key": "beta.beta-secret-88"},
        json={"name": "../acme/audit.json", "content": "pwn"},
    )
    assert traversal.status_code == 400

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
