from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """12-factor typed service configuration backed by environment variables."""

    model_config = SettingsConfigDict(env_prefix="SVC_", extra="ignore")

    service_name: str = "billing-api"
    api_token: SecretStr = SecretStr("")
    timeout_sec: float = Field(default=5.0, gt=0.0)
    max_retries: int = Field(default=2, ge=0)

    # TODO: add field_validators rejecting blank service_name and empty api_token
    _ = field_validator
