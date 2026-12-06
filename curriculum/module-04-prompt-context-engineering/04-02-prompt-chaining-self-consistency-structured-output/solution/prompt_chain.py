from __future__ import annotations

from collections.abc import Callable
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

TicketSeverity = Literal["low", "medium", "high", "critical"]


class LLMProtocol(Protocol):
    def complete(self, prompt: str, *, temperature: float = 0.0) -> str: ...


class RepairExhaustedError(RuntimeError):
    """Raised when structured output validation fails after all repair attempts."""


class TicketExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: str = Field(min_length=1)
    category: str = Field(min_length=1)
    severity: TicketSeverity
    summary: str = Field(min_length=1)


class SelfConsistencyResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    winner: str
    vote_counts: dict[str, int]
    total_samples: int
    tie_broken: bool


class ChainReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    extraction: TicketExtraction
    repair_attempts: int
    consensus: SelfConsistencyResult
    final_action: str


def extract_with_repair[T: BaseModel](
    llm: LLMProtocol,
    prompt: str,
    schema: type[T],
    *,
    max_repairs: int = 2,
) -> tuple[T, int]:
    """Extract and validate a Pydantic model with a bounded repair loop."""
    if max_repairs < 0:
        raise ValueError("max_repairs must be >= 0")

    current_prompt = prompt
    last_error: ValidationError | None = None
    for attempt in range(max_repairs + 1):
        raw = llm.complete(current_prompt, temperature=0.0)
        try:
            parsed = schema.model_validate_json(raw)
            return parsed, attempt
        except ValidationError as exc:
            last_error = exc
            current_prompt = (
                f"{prompt}\n\n"
                f"Previous output failed schema validation:\n{exc}\n"
                "Return ONLY valid JSON matching the schema."
            )

    raise RepairExhaustedError(
        f"Failed to validate {schema.__name__} after {max_repairs} repairs: {last_error}"
    )


def self_consistency_vote(
    llm: LLMProtocol,
    prompt: str,
    *,
    num_samples: int = 3,
    temperature: float = 0.7,
    extractor: Callable[[str], str] | None = None,
) -> SelfConsistencyResult:
    """Sample num_samples completions and select the majority answer."""
    if num_samples < 1:
        raise ValueError("num_samples must be >= 1")

    vote_counts: dict[str, int] = {}
    for _ in range(num_samples):
        raw = llm.complete(prompt, temperature=temperature)
        candidate = extractor(raw) if extractor is not None else raw.strip()
        vote_counts[candidate] = vote_counts.get(candidate, 0) + 1

    max_votes = max(vote_counts.values())
    leaders = [k for k, count in vote_counts.items() if count == max_votes]
    return SelfConsistencyResult(
        winner=leaders[0],
        vote_counts=vote_counts,
        total_samples=num_samples,
        tie_broken=len(leaders) > 1,
    )


def run_triage_chain(
    llm: LLMProtocol,
    raw_ticket: str,
    *,
    max_repairs: int = 2,
    num_votes: int = 3,
) -> ChainReport:
    """Run a 3-stage prompt chain for ticket extraction, routing vote, and action."""
    extraction_prompt = (
        "STAGE: EXTRACT_TICKET\n"
        "Extract ticket_id, category, severity, and summary as JSON.\n"
        f"Ticket:\n{raw_ticket}"
    )
    extraction, repair_attempts = extract_with_repair(
        llm,
        extraction_prompt,
        TicketExtraction,
        max_repairs=max_repairs,
    )

    routing_prompt = (
        "STAGE: ROUTE_VOTE\n"
        f"ticket_id={extraction.ticket_id} "
        f"category={extraction.category} "
        f"severity={extraction.severity}\n"
        "Select the target support queue."
    )
    consensus = self_consistency_vote(
        llm,
        routing_prompt,
        num_samples=num_votes,
        temperature=0.7,
    )

    action_prompt = (
        "STAGE: FINAL_ACTION\n"
        f"ticket_id={extraction.ticket_id} queue={consensus.winner}\n"
        "Produce a concise next action."
    )
    final_action = llm.complete(action_prompt, temperature=0.0).strip()

    return ChainReport(
        extraction=extraction,
        repair_attempts=repair_attempts,
        consensus=consensus,
        final_action=final_action,
    )
