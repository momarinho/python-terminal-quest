from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, status
from models import Actor, NoteCreateRequest, NotePublicResponse, NoteUpdateRequest  # noqa: F401


def get_actor(
    x_tenant_id: Annotated[str | None, Header()] = None,
    x_user_id: Annotated[str | None, Header()] = None,
) -> Actor:
    """Validate X-Tenant-ID and X-User-ID headers, raising HTTPException(401) if blank/missing."""
    # TODO: strip headers and raise HTTPException(status_code=401) when either is missing or blank
    _ = (x_tenant_id, x_user_id)
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Implement get_actor")


def create_app() -> FastAPI:
    app = FastAPI(title="Multi-Tenant Notes API")
    notes: dict[int, dict[str, object]] = {}
    seq = 0

    @app.post("/notes", status_code=status.HTTP_201_CREATED)
    def create_note(
        payload: NoteCreateRequest,
        actor: Annotated[Actor, Depends(get_actor)],
    ) -> object:
        # TODO: increment seq, store note under (actor.tenant_id, actor.user_id) with
        # internal_risk_flag="LOW" and audit_secret="internal-only", and return NotePublicResponse
        _ = (payload, actor, notes, seq)
        raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Implement create_note")

    @app.get("/notes/{note_id}")
    def get_note(
        note_id: int,
        actor: Annotated[Actor, Depends(get_actor)],
    ) -> object:
        # TODO: enforce tenant_id + owner_id isolation (404 on missing/unauthorized) and return NotePublicResponse
        _ = (note_id, actor)
        raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Implement get_note")

    @app.patch("/notes/{note_id}")
    def update_note(
        note_id: int,
        payload: NoteUpdateRequest,
        actor: Annotated[Actor, Depends(get_actor)],
    ) -> object:
        # TODO: enforce tenant_id + owner_id isolation (404), update supplied fields, and return NotePublicResponse
        _ = (note_id, payload, actor)
        raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Implement update_note")

    return app
