from pydantic import BaseModel, ConfigDict, Field  # noqa: F401


class Actor(BaseModel):
    tenant_id: str
    user_id: str


class NoteCreateRequest(BaseModel):
    """Input schema for POST /notes. Must set ConfigDict(extra='forbid')."""

    title: str = Field(min_length=1)
    body: str = Field(min_length=1)


class NoteUpdateRequest(BaseModel):
    """Input schema for PATCH /notes/{note_id}. Must set ConfigDict(extra='forbid')."""

    title: str | None = Field(default=None, min_length=1)
    body: str | None = Field(default=None, min_length=1)


class NotePublicResponse(BaseModel):
    """Public response projection omitting internal_risk_flag and audit_secret."""

    id: int
    tenant_id: str
    owner_id: str
    title: str
    body: str
