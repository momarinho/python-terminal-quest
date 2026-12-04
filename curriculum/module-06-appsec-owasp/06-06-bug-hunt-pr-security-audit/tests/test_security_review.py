from __future__ import annotations

from pathlib import Path

import pytest
from app import create_audit_app
from fastapi.testclient import TestClient
from guards import SecurityAuditError, resolve_report_file, validate_outbound_url


def test_secondary_export_route_enforces_bola_isolation(tmp_path: Path) -> None:
    app = create_audit_app(
        base_dir=tmp_path,
        resolver=lambda host: ["93.184.216.34"] if host == "hooks.example.com" else [],
        http_fetch=lambda url, pinned_ip: (200, {}, f"ok:{url}:{pinned_ip}"),
    )
    client = TestClient(app)

    ok = client.get("/reports/rep-1/export", headers={"Authorization": "Bearer tok-alpha"})
    assert ok.status_code == 200
    assert "Tenant A Q4 Ledger" in ok.json()["export_csv"]

    cross = client.get("/reports/rep-2/export", headers={"Authorization": "Bearer tok-alpha"})
    assert cross.status_code == 404


def test_artifacts_endpoint_scopes_by_tenant_and_sanitizes_400(tmp_path: Path) -> None:
    (tmp_path / "tenant-a").mkdir()
    (tmp_path / "tenant-b").mkdir()
    (tmp_path / "tenant-a" / "alpha.txt").write_text("alpha-only", encoding="utf-8")
    (tmp_path / "tenant-b" / "secret.txt").write_text("beta-secret", encoding="utf-8")

    app = create_audit_app(
        base_dir=tmp_path,
        resolver=lambda _host: ["93.184.216.34"],
        http_fetch=lambda url, pinned_ip: (200, {}, f"ok:{url}:{pinned_ip}"),
    )
    client = TestClient(app)

    own = client.get("/artifacts/alpha.txt", headers={"Authorization": "Bearer tok-alpha"})
    assert own.status_code == 200
    assert own.json()["content"] == "alpha-only"

    cross = client.get("/artifacts/secret.txt", headers={"Authorization": "Bearer tok-alpha"})
    assert cross.status_code == 404

    escape = client.get("/artifacts/%2e%2e/tenant-b/secret.txt", headers={"Authorization": "Bearer tok-alpha"})
    assert escape.status_code == 400
    detail = escape.json()["detail"]
    assert "tenant-b" not in detail
    assert str(tmp_path) not in detail

    (tmp_path / "tenant-a" / "link.txt").symlink_to(tmp_path / "tenant-b" / "secret.txt")
    symlink_escape = client.get("/artifacts/link.txt", headers={"Authorization": "Bearer tok-alpha"})
    assert symlink_escape.status_code == 400
    assert "tenant-b" not in symlink_escape.json()["detail"]
    assert str(tmp_path) not in symlink_escape.json()["detail"]


def test_ssrf_blocks_ipv4_mapped_ipv6_pins_ip_and_blocks_redirects(tmp_path: Path) -> None:
    seen_fetches: list[tuple[str, str]] = []

    def resolver(host: str) -> list[str]:
        if host == "public.example.com":
            return ["93.184.216.34"]
        if host == "cdn.example.com":
            return ["93.184.216.35"]
        if host == "mapped.example.com":
            return ["::ffff:169.254.169.254"]
        if host == "internal-redirect.local":
            return ["10.0.0.5"]
        if host == "badip.example.com":
            return ["not-an-ip"]
        return []

    def http_fetch(url: str, pinned_ip: str) -> tuple[int, dict[str, str], str]:
        seen_fetches.append((url, pinned_ip))
        if url.startswith("https://public.example.com/start"):
            return (302, {"location": "https://internal-redirect.local/latest/meta-data"}, "")
        if url.startswith("https://public.example.com/hop"):
            return (302, {"location": "https://cdn.example.com/final"}, "")
        return (200, {}, f"public-ok@{pinned_ip}")

    assert validate_outbound_url("https://public.example.com/ok", resolver) == "https://public.example.com/ok"

    for bad_url in (
        "https://mapped.example.com/hook",
        "https://unknown.example.com/hook",
        "https://badip.example.com/hook",
    ):
        with pytest.raises(SecurityAuditError):
            validate_outbound_url(bad_url, resolver)

    app = create_audit_app(base_dir=tmp_path, resolver=resolver, http_fetch=http_fetch)
    client = TestClient(app)

    ok_res = client.post(
        "/preview",
        json={"url": "https://public.example.com/hop"},
        headers={"Authorization": "Bearer tok-alpha"},
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["preview"] == "public-ok@93.184.216.35"
    assert seen_fetches == [
        ("https://public.example.com/hop", "93.184.216.34"),
        ("https://cdn.example.com/final", "93.184.216.35"),
    ]

    redirect_res = client.post(
        "/preview",
        json={"url": "https://public.example.com/start"},
        headers={"Authorization": "Bearer tok-alpha"},
    )
    assert redirect_res.status_code == 400
    detail = redirect_res.json()["detail"]
    assert "10.0.0.5" not in detail
    assert "internal-redirect.local" not in detail


def test_symlink_and_sibling_prefix_traversal_blocked(tmp_path: Path) -> None:
    base_dir = tmp_path / "reports"
    sibling_dir = tmp_path / "reports_secret"
    base_dir.mkdir()
    sibling_dir.mkdir()
    (base_dir / "q1.txt").write_text("public-report", encoding="utf-8")
    secret_file = sibling_dir / "keys.txt"
    secret_file.write_text("AWS_SECRET=top-secret", encoding="utf-8")

    # Sibling prefix attack (reports_secret vs reports) and symlink escape
    with pytest.raises(SecurityAuditError):
        resolve_report_file(base_dir, "../reports_secret/keys.txt")

    link_path = base_dir / "leak.txt"
    link_path.symlink_to(secret_file)
    with pytest.raises(SecurityAuditError):
        resolve_report_file(base_dir, "leak.txt")

    assert resolve_report_file(base_dir, "q1.txt") == (base_dir / "q1.txt").resolve()
