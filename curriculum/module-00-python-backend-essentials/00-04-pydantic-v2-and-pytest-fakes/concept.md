## Pydantic v2 Boundaries & `pytest` Test Doubles

Unvalidated `dict[str, object]` payloads and brittle `unittest.mock.patch` suites are two of the fastest ways a Python backend becomes unmaintainable. At system boundaries, **Pydantic v2** validates discriminated unions (`TypeAdapter`), rejects unknown fields (`ConfigDict(extra="forbid")`), and masks credentials (`SecretStr`). Inside your application core, **structural `Protocol` Fakes, Stubs, and Spies** replace monkeypatching with fast, refactor-safe test doubles.

### Contracts
1. **`settings.py` — `AppSettings(BaseSettings)`:**
   * `model_config = SettingsConfigDict(env_prefix="SVC_", extra="ignore")`
   * Fields: `service_name: str = "billing-api"`, `api_token: SecretStr` (required), `timeout_sec: float = Field(default=5.0, gt=0.0)`, `max_retries: int = Field(default=2, ge=0)`.
   * `@field_validator("service_name")` strips whitespace and rejects blank strings (`ValueError`).
   * `@field_validator("api_token")` rejects empty/whitespace-only `value.get_secret_value()` (`ValueError`).

2. **`events_schema.py` — Discriminated Union & Strict Envelope:**
   * `CardChargeEvent`: `kind: Literal["card"]`, `amount: Decimal = Field(gt=Decimal("0"))`, `last4: str` (validated as exactly 4 ASCII digits).
   * `PixTransferEvent`: `kind: Literal["pix"]`, `amount: Decimal = Field(gt=Decimal("0"))`, `pix_key: str = Field(min_length=1)`.
   * `RefundEvent`: `kind: Literal["refund"]`, `amount: Decimal = Field(gt=Decimal("0"))`, `partial: bool = False`, `reason: str | None = None`, with `@model_validator(mode="after")` requiring non-blank `reason` when `partial is True`.
   * `PaymentPayload = Annotated[CardChargeEvent | PixTransferEvent | RefundEvent, Field(discriminator="kind")]` validated via a module-level `TypeAdapter(PaymentPayload)`.
   * `WebhookEnvelope`: `model_config = ConfigDict(extra="forbid")`, `event_id: str = Field(min_length=1)` (stripped & non-blank), `payload: PaymentPayload`.
   * Functions: `parse_payload(raw)`, `parse_webhook(raw)`, and `serialize_envelope(envelope) -> envelope.model_dump(mode="json")`.

3. **`doubles.py` & `notifier_service.py` — `Protocol` Test Doubles:**
   * `FakeUserRepo(emails)`: normalizes stored emails (`.strip().lower()`) and implements `exists(email) -> bool`.
   * `StubTokenGenerator(fixed_token="tok-fixed")`: returns `self.fixed_token` from `next_token()`.
   * `SpyEmailSender`: records `(to, token)` in `self.sent`; `close()` clears `self.sent` and sets `self.closed = True`; `send()` raises `RuntimeError` if `self.closed` is `True`.
   * `PasswordResetService(users, tokens, mailer).request_reset(email)`: normalizes `email.strip().lower()`, returns `False` if blank or `not self.users.exists(normalized)`, otherwise generates a token, calls `self.mailer.send(normalized, token)`, and returns `True`.
