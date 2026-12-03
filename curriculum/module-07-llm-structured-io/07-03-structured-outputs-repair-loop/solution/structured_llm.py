from __future__ import annotations

import re
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError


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
    fenced = _FENCE_RE.search(raw_text)
    search_text = fenced.group(1) if fenced else raw_text

    start = search_text.find("{")
    if start == -1:
        raise ValueError("No JSON object found in LLM response")

    depth = 0
    in_string = False
    escaped = False
    for idx in range(start, len(search_text)):
        ch = search_text[idx]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue

        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return search_text[start : idx + 1].strip()

    raise ValueError("No complete JSON object found in LLM response")


def generate_structured_output[ModelT: BaseModel](
    client: LlmClient,
    base_prompt: str,
    schema: type[ModelT],
    *,
    max_retries: int = 2,
) -> tuple[ModelT, int]:
    """Call client and retry with Pydantic ValidationError (`str(exc)`) feedback up to max_retries."""
    if max_retries < 0:
        raise ValueError("max_retries must be non-negative")

    prompt = base_prompt
    last_error = ""

    for attempt in range(1, max_retries + 2):
        raw = client.complete(prompt)
        try:
            json_text = extract_json_block(raw)
            model = schema.model_validate_json(json_text)
            return model, attempt
        except (ValidationError, ValueError) as exc:
            last_error = str(exc)
            prompt = (
                f"{base_prompt}\n\n"
                f"Previous response failed validation with error:\n{last_error}\n"
                "Return ONLY a valid JSON object matching the schema."
            )

    raise StructuredOutputExhaustedError(
        f"Failed after {max_retries + 1} attempts. Last error: {last_error}"
    )


def generate_structured_triage(
    client: LlmClient,
    event_summary: str,
    max_retries: int = 2,
) -> tuple[IncidentTriage, int]:
    """Classify an incident into IncidentTriage using the bounded repair loop."""
    base_prompt = (
        "Classify incident and respond with JSON matching IncidentTriage:\n"
        f"{event_summary}"
    )
    return generate_structured_output(
        client,
        base_prompt,
        IncidentTriage,
        max_retries=max_retries,
    )
