from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, status
from models import Actor, NoteCreateRequest, NotePublicResponse, NoteUpdateRequest


def get_actor(
    x_tenant_id: Annotated[str | None, Header()] = None,
    x_user_id: Annotated[str | None, Header()] = None,
) -> Actor:
    """Validate X-Tenant-ID and X-User-ID headers, raising HTTPException(401) if blank/missing."""
    if not x_tenant_id or not x_tenant_id.strip() or not x_user_id or not x_user_id.strip():
        raise HTTPException(status_code=401, detail="Missing tenant or user header")
    return Actor(tenant_id=x_tenant_id.strip(), user_id=x_user_id.strip())


def create_app() -> FastAPI:
    app = FastAPI(title="Multi-Tenant Notes API")
    notes: dict[int, dict[str, object]] = {}
    seq = 0

    @app.post("/notes", status_code=status.HTTP_201_CREATED, response_model=NotePublicResponse)
    def create_note(
        payload: NoteCreateRequest,
        actor: Annotated[Actor, Depends(get_actor)],
    ) -> NotePublicResponse:
        nonlocal seq
        seq += 1
        record: dict[str, object] = {
            "id": seq,
            "tenant_id": actor.tenant_id,
            "owner_id": actor.user_id,
            "title": payload.title,
            "body": payload.body,
            "internal_risk_flag": "LOW",
            "audit_secret": "internal-only",
        }
        notes[seq] = record
        return NotePublicResponse.model_validate(record)

    @app.get("/notes/{note_id}", response_model=NotePublicResponse)
    def get_note(
        note_id: int,
        actor: Annotated[Actor, Depends(get_actor)],
    ) -> NotePublicResponse:
        # TODO: enforce tenant_id + owner_id isolation, raising 404 on unauthorized access
        record = notes.get(note_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Note not found")
        return NotePublicResponse.model_validate(record)

    @app.patch("/notes/{note_id}", response_model=NotePublicResponse)
    def update_note(
        note_id: int,
        payload: NoteUpdateRequest,
        actor: Annotated[Actor, Depends(get_actor)],
    ) -> NotePublicResponse:
        # TODO: enforce tenant_id + owner_id isolation (404) before updating title/body
        record = notes.get(note_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Note not found")
        if payload.title is not None:
            record["title"] = payload.title
        if payload.body is not None:
            record["body"] = payload.body
        return NotePublicResponse.model_validate(record)

    return app
