from __future__ import annotations

from collections.abc import Callable
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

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
    """Extract and validate a Pydantic model with a bounded repair loop.

    Contract:
    - Raise ValueError if max_repairs < 0.
    - Call llm.complete(current_prompt, temperature=0.0) and validate with
      schema.model_validate_json(raw).
    - On ValidationError, retry up to max_repairs times with a prompt containing
      the validation error details (at most 1 + max_repairs total calls).
    - Return (validated_model, repair_attempts) where repair_attempts == 0 on
      first-try success.
    - Raise RepairExhaustedError if all attempts fail.
    """
    raise NotImplementedError("Implement extract_with_repair")


def self_consistency_vote(
    llm: LLMProtocol,
    prompt: str,
    *,
    num_samples: int = 3,
    temperature: float = 0.7,
    extractor: Callable[[str], str] | None = None,
) -> SelfConsistencyResult:
    """Sample num_samples completions and select the majority answer.

    Contract:
    - Raise ValueError if num_samples < 1.
    - Call llm.complete(prompt, temperature=temperature) num_samples times.
    - Normalize each output with extractor(raw) if provided, else raw.strip().
    - Return SelfConsistencyResult with winner, vote_counts, total_samples, and
      tie_broken (True if >= 2 candidates share the max vote count; pick first-seen).
    """
    raise NotImplementedError("Implement self_consistency_vote")


def run_triage_chain(
    llm: LLMProtocol,
    raw_ticket: str,
    *,
    max_repairs: int = 2,
    num_votes: int = 3,
) -> ChainReport:
    """Run a 3-stage prompt chain:
    1. extract_with_repair(..., TicketExtraction, max_repairs=max_repairs)
       using a prompt containing raw_ticket.
    2. self_consistency_vote(..., num_samples=num_votes, temperature=0.7)
       using a prompt containing extraction.ticket_id, extraction.category,
       and extraction.severity.
    3. llm.complete(action_prompt, temperature=0.0) using extraction.ticket_id
       and consensus.winner, returning raw.strip() as final_action.
    """
    raise NotImplementedError("Implement run_triage_chain")
