## Pydantic v2: `ConfigDict`, `SecretStr`, Discriminated Unions & `TypeAdapter`

Validate untrusted configuration and polymorphic JSON at the service boundary—never inside inner domain loops.

### Contract (`settings.py` + `events_schema.py`)
1. **`settings.py` -> `AppSettings(BaseSettings)`:**
   * Configure `model_config = SettingsConfigDict(env_prefix="SVC_", extra="ignore")`.
   * Fields: `service_name: str = "billing-api"`, `api_token: SecretStr`, `timeout_sec: float = Field(default=5.0, gt=0.0)`, `max_retries: int = Field(default=2, ge=0)`.
   * `@field_validator("service_name")`: strip and reject blank strings with `ValueError`.
   * `@field_validator("api_token")`: reject blank `.get_secret_value().strip()` with `ValueError`.

2. **`events_schema.py` -> Discriminated Unions & `TypeAdapter`:**
   * `CardChargeEvent`: `kind: Literal["card"]`, `amount: Decimal > 0`, `last4: str` (4 ASCII digits via `@field_validator`).
   * `PixTransferEvent`: `kind: Literal["pix"]`, `amount: Decimal > 0`, `pix_key: str` (`min_length=1`).
   * `RefundEvent`: `kind: Literal["refund"]`, `amount: Decimal > 0`, `partial: bool = False`, `reason: str | None = None` (`@model_validator(mode="after")` requiring non-blank `reason` when `partial=True`).
   * `PaymentPayload = Annotated[CardChargeEvent | PixTransferEvent | RefundEvent, Field(discriminator="kind")]`.
   * `parse_payload(raw: dict[str, object]) -> CardChargeEvent | PixTransferEvent | RefundEvent`: validate standalone union using `TypeAdapter(PaymentPayload).validate_python(raw)`.
   * `WebhookEnvelope(BaseModel)`: `model_config = ConfigDict(extra="forbid")`, `event_id: str` (stripped non-blank), `payload: PaymentPayload`.
   * `parse_webhook(raw: dict[str, object]) -> WebhookEnvelope` and `serialize_envelope(env: WebhookEnvelope) -> dict[str, object]` (`env.model_dump(mode="json")`).
