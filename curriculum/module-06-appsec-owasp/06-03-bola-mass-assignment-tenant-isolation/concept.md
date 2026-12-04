## Concept: OWASP API1 (BOLA/IDOR) & API3 (Mass Assignment / BOPLA)

The #1 vulnerability in real multi-tenant SaaS APIs is **Broken Object Level Authorization (BOLA / IDOR)**: trusting an object ID in the path (`GET /notes/42`) without checking `tenant_id` and `owner_id`. Equally dangerous is **API3 (BOPLA / Mass Assignment)**: binding raw request payloads onto internal models (`role`, `is_admin`, `tenant_id`) or returning internal DB fields in responses.

### Trusted-Gateway Assumptions for `X-Tenant-ID` / `X-User-ID`
Reading identity headers (`X-Tenant-ID`, `X-User-ID`) directly is **only safe behind a trusted API gateway or ingress proxy**. Never expose an app that trusts raw client-supplied identity headers directly to the public internet—an attacker could simply send `X-Tenant-ID: victim-corp` to impersonate any tenant. In production:
1. The **API gateway** terminates external TLS and verifies the caller's cryptographic credential (e.g., JWT, OAuth2 token, mTLS client certificate, or API key).
2. The gateway **strips and overwrites** any inbound `X-Tenant-ID` / `X-User-ID` headers from the client before forwarding.
3. Backend services accept those headers **only** over a private/authenticated internal hop (VPC boundary or mTLS service mesh) where direct external traffic cannot bypass the gateway.

### Exact Specifications (`models.py` + `app.py`)
1. **`models.py` (`extra="forbid"` + Explicit Output Projection):**
   - `Actor`: fields `tenant_id: str`, `user_id: str`.
   - `NoteCreateRequest(BaseModel)`: `model_config = ConfigDict(extra="forbid")`, `title: str` (`min_length=1`), `body: str` (`min_length=1`). Attempts to inject `role`, `is_admin`, `tenant_id`, or unknown keys MUST trigger HTTP `422`.
   - `NoteUpdateRequest(BaseModel)`: `model_config = ConfigDict(extra="forbid")`, optional `title: str | None = None`, optional `body: str | None = None`.
   - `NotePublicResponse(BaseModel)`: strictly `id: int`, `tenant_id: str`, `owner_id: str`, `title: str`, `body: str`. Must **never** expose internal fields (`internal_risk_flag`, `audit_secret`).
2. **`app.py` (`create_app() -> FastAPI`):**
   - Dependency `get_actor` reads `X-Tenant-ID` and `X-User-ID` HTTP headers; raises `HTTPException(status_code=401)` if either header is missing or blank.
   - `POST /notes` (`status_code=201`, returns `NotePublicResponse`): stores note under `(actor.tenant_id, actor.user_id)` with internal fields `"internal_risk_flag": "LOW"` and `"audit_secret": "internal-only"`, returning only `NotePublicResponse`.
   - `GET /notes/{note_id}` (`response_model=NotePublicResponse`): enforces BOTH `tenant_id == actor.tenant_id` AND `owner_id == actor.user_id`. Cross-tenant or non-owner requests MUST return HTTP `404` (anti-enumeration), not `403`.
   - `PATCH /notes/{note_id}` (`response_model=NotePublicResponse`): applies same `404` ownership + tenant guard, updates supplied non-None fields, returns `NotePublicResponse`.
