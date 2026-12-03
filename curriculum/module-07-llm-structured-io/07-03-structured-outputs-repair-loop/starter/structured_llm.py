from __future__ import annotations

import re
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class StructuredOutputExhaustedError(RuntimeError):
    """Raised when the LLM fails to produce valid structured output within max_retries."""


class IncidentTriage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    severity: Literal["low", "medium", "high", "critical"]
    root_cause: str = Field(min_length=5)
    retryable: bool
    action_items: list[str] = Field(min_length=1)


class LlmClient(Protocol):
    def complete(self, prompt: str) -> str: ...


_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)


def extract_json_block(raw_text: str) -> str:
    """Strip markdown code fences and isolate the first balanced JSON object substring."""
    # TODO: Handle fenced ```json ... ``` blocks and balanced {...} scanning (respecting strings)
    raise NotImplementedError("TODO: extract_json_block")


def generate_structured_output[ModelT: BaseModel](
    client: LlmClient,
    base_prompt: str,
    schema: type[ModelT],
    *,
    max_retries: int = 2,
) -> tuple[ModelT, int]:
    """Call client and retry with Pydantic ValidationError (`str(exc)`) feedback up to max_retries."""
    # TODO: Validate max_retries >= 0, run up to 1 + max_retries attempts, raise StructuredOutputExhaustedError
    raise NotImplementedError("TODO: generate_structured_output")


def generate_structured_triage(
    client: LlmClient,
    event_summary: str,
    max_retries: int = 2,
) -> tuple[IncidentTriage, int]:
    """Classify an incident into IncidentTriage using the bounded repair loop."""
    # TODO: Delegate to generate_structured_output with IncidentTriage
    raise NotImplementedError("TODO: generate_structured_triage")
