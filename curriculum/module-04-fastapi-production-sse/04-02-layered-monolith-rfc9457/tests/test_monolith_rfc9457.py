import ast
from pathlib import Path

import errors
import service
from app import create_app, get_repo
from domain import InMemoryTicketRepo
from fastapi.testclient import TestClient


def test_domain_errors_and_service_have_no_fastapi_imports() -> None:
    for mod in (errors, service):
        assert mod.__file__ is not None
        tree = ast.parse(Path(mod.__file__).read_text(encoding="utf-8"))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        assert "fastapi" not in imported
        assert "starlette" not in imported


def test_layered_crud_with_dependency_override_and_conflict() -> None:
    app = create_app()
    fake_repo = InMemoryTicketRepo()
    app.dependency_overrides[get_repo] = lambda: fake_repo
    client = TestClient(app)

    created = client.post(
        "/tickets",
        json={"id": " tkt-1 ", "title": "  Fix cache ", "priority": 1},
    )
    assert created.status_code == 201
    assert created.json() == {"id": "tkt-1", "title": "Fix cache", "priority": 1}

    fetched = client.get("/tickets/tkt-1")
    assert fetched.status_code == 200
    assert fetched.json() == {"id": "tkt-1", "title": "Fix cache", "priority": 1}

    dup = client.post("/tickets", json={"id": "tkt-1", "title": "Duplicate", "priority": 2})
    assert dup.status_code == 409
    assert dup.headers["content-type"].startswith("application/problem+json")
    dup_body = dup.json()
    assert dup_body["type"] == "urn:problem:conflict"
    assert dup_body["status"] == 409
    assert dup_body["instance"] == "/tickets"


def test_rfc9457_not_found_forbidden_and_validation_errors() -> None:
    app = create_app()
    app.dependency_overrides[get_repo] = lambda: InMemoryTicketRepo()
    client = TestClient(app)

    missing = client.get("/tickets/missing")
    assert missing.status_code == 404
    assert missing.headers["content-type"].startswith("application/problem+json")
    assert missing.json()["type"] == "urn:problem:not-found"
    assert missing.json()["instance"] == "/tickets/missing"

    forbidden = client.get("/tickets/restricted")
    assert forbidden.status_code == 403
    assert forbidden.headers["content-type"].startswith("application/problem+json")
    assert forbidden.json()["type"] == "urn:problem:forbidden"

    invalid = client.post("/tickets", json={"id": "tkt-2", "title": "Bad", "priority": 99})
    assert invalid.status_code == 422
    assert invalid.headers["content-type"].startswith("application/problem+json")
    inv_body = invalid.json()
    assert inv_body["type"] == "urn:problem:validation-error"
    assert inv_body["status"] == 422
    assert len(inv_body["errors"]) == 1
