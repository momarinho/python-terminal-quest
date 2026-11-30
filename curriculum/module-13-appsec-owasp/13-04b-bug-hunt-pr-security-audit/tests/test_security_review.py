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
        http_fetch=lambda url: (200, {}, f"ok:{url}"),
    )
    client = TestClient(app)

    ok = client.get("/reports/rep-1/export", headers={"Authorization": "Bearer tok-alpha"})
    assert ok.status_code == 200
    assert "Tenant A Q4 Ledger" in ok.json()["export_csv"]

    cross = client.get("/reports/rep-2/export", headers={"Authorization": "Bearer tok-alpha"})
    assert cross.status_code == 404


def test_ssrf_blocks_ipv4_mapped_ipv6_and_redirect_hops(tmp_path: Path) -> None:
    def resolver(host: str) -> list[str]:
        if host == "public.example.com":
            return ["93.184.216.34"]
        if host == "mapped.example.com":
            return ["::ffff:169.254.169.254"]
        if host == "internal-redirect.local":
            return ["10.0.0.5"]
        return []

    def http_fetch(url: str) -> tuple[int, dict[str, str], str]:
        if url.startswith("https://public.example.com/start"):
            return (302, {"Location": "https://internal-redirect.local/latest/meta-data"}, "")
        return (200, {}, "public-ok")

    with pytest.raises(SecurityAuditError):
        validate_outbound_url("https://mapped.example.com/hook", resolver)

    app = create_audit_app(base_dir=tmp_path, resolver=resolver, http_fetch=http_fetch)
    client = TestClient(app)

    redirect_res = client.post(
        "/preview",
        json={"url": "https://public.example.com/start"},
        headers={"Authorization": "Bearer tok-alpha"},
    )
    assert redirect_res.status_code == 400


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
