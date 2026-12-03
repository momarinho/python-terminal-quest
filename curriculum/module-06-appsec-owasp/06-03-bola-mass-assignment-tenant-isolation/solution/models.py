from pydantic import BaseModel, ConfigDict, Field


class Actor(BaseModel):
    tenant_id: str
    user_id: str


class NoteCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)
    body: str = Field(min_length=1)


class NoteUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1)
    body: str | None = Field(default=None, min_length=1)


class NotePublicResponse(BaseModel):
    id: int
    tenant_id: str
    owner_id: str
    title: str
    body: str
