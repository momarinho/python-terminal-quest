from app import create_app
from fastapi.testclient import TestClient


def test_bola_blocks_cross_tenant_and_non_owner_with_404() -> None:
    client = TestClient(create_app())
    created = client.post(
        "/notes",
        headers={"X-Tenant-ID": "acme", "X-User-ID": "alice"},
        json={"title": "Q4 Audit", "body": "Internal review"},
    )
    assert created.status_code == 201
    note_id = created.json()["id"]

    # Same tenant, different user -> 404 (no ID enumeration)
    peer = client.get(
        f"/notes/{note_id}",
        headers={"X-Tenant-ID": "acme", "X-User-ID": "bob"},
    )
    assert peer.status_code == 404

    # Different tenant, same user name -> 404 + cannot PATCH
    cross = client.patch(
        f"/notes/{note_id}",
        headers={"X-Tenant-ID": "evilcorp", "X-User-ID": "alice"},
        json={"title": "Hijacked"},
    )
    assert cross.status_code == 404

    own = client.get(
        f"/notes/{note_id}",
        headers={"X-Tenant-ID": "acme", "X-User-ID": "alice"},
    )
    assert own.status_code == 200
    assert own.json()["title"] == "Q4 Audit"
    assert "internal_risk_flag" not in own.json()
    assert "audit_secret" not in own.json()

    updated = client.patch(
        f"/notes/{note_id}",
        headers={"X-Tenant-ID": "acme", "X-User-ID": "alice"},
        json={"body": "Updated review"},
    )
    assert updated.status_code == 200
    assert updated.json()["body"] == "Updated review"
    assert "internal_risk_flag" not in updated.json()
    assert "audit_secret" not in updated.json()

    patch_mass = client.patch(
        f"/notes/{note_id}",
        headers={"X-Tenant-ID": "acme", "X-User-ID": "alice"},
        json={"title": "Updated", "is_admin": True},
    )
    assert patch_mass.status_code == 422


def test_mass_assignment_and_sensitive_field_projection() -> None:
    client = TestClient(create_app())
    injected = client.post(
        "/notes",
        headers={"X-Tenant-ID": "acme", "X-User-ID": "alice"},
        json={
            "title": "Legit",
            "body": "Data",
            "tenant_id": "other-tenant",
            "is_admin": True,
        },
    )
    assert injected.status_code == 422

    ok = client.post(
        "/notes",
        headers={"X-Tenant-ID": "acme", "X-User-ID": "alice"},
        json={"title": "Legit", "body": "Safe body"},
    )
    assert ok.status_code == 201
    body = ok.json()
    assert "internal_risk_flag" not in body
    assert "audit_secret" not in body


def test_missing_headers_return_401() -> None:
    client = TestClient(create_app())
    assert client.post("/notes", json={"title": "A", "body": "B"}).status_code == 401
