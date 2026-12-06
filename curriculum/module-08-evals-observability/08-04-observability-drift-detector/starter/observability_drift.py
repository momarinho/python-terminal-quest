from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import Decimal

_ACTIVE_TRACE_ID: ContextVar[str | None] = ContextVar("active_trace_id", default=None)
_SPAN_STACK: ContextVar[tuple[str, ...]] = ContextVar("span_stack", default=())


@dataclass(frozen=True)
class SpanRecord:
    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    kind: str
    start_ms: float
    end_ms: float
    duration_ms: float
    status: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: Decimal
    attributes: dict[str, str]
    error_type: str | None


@dataclass(frozen=True)
class TraceMetrics:
    trace_id: str
    span_count: int
    error_count: int
    total_prompt_tokens: int
    total_completion_tokens: int
    total_cost_usd: Decimal
    total_latency_ms: float


class SpanHandle:
    def __init__(self, attributes: dict[str, str] | None = None) -> None:
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.cost_usd = Decimal("0")
        self.attributes: dict[str, str] = dict(attributes or {})

    def record_usage(
        self,
        *,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: Decimal,
    ) -> None:
        """Accumulate non-negative token counts and Decimal cost_usd; raise ValueError on negative inputs."""
        raise NotImplementedError("Implement SpanHandle.record_usage")

    def set_attribute(self, key: str, value: str) -> None:
        """Set a string attribute on the active span."""
        raise NotImplementedError("Implement SpanHandle.set_attribute")


class TelemetryCollector:
    def __init__(
        self,
        *,
        clock_ms: Callable[[], float] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._clock_ms = clock_ms or (lambda: time.monotonic() * 1000.0)
        self._id_factory = id_factory
        self._counter = 0
        self.spans: list[SpanRecord] = []

    def _next_id(self, prefix: str) -> str:
        if self._id_factory is not None:
            return self._id_factory()
        self._counter += 1
        return f"{prefix}-{self._counter}"

    @contextmanager
    def trace(self, trace_id: str | None = None) -> Iterator[str]:
        """Activate a trace_id and empty span stack in ContextVars, restoring both in finally."""
        raise NotImplementedError("Implement TelemetryCollector.trace")

    @contextmanager
    def span(
        self,
        name: str,
        *,
        kind: str = "internal",
        attributes: dict[str, str] | None = None,
    ) -> Iterator[SpanHandle]:
        """Record a nested SpanRecord under the active trace; raise RuntimeError if no trace is active."""
        raise NotImplementedError("Implement TelemetryCollector.span")

    def spans_for_trace(self, trace_id: str) -> list[SpanRecord]:
        """Return all recorded SpanRecords matching trace_id."""
        raise NotImplementedError("Implement TelemetryCollector.spans_for_trace")

    def summarize_trace(self, trace_id: str) -> TraceMetrics:
        """Aggregate TraceMetrics for trace_id; raise KeyError if no spans exist for trace_id."""
        raise NotImplementedError("Implement TelemetryCollector.summarize_trace")


@dataclass(frozen=True)
class DataDriftReport:
    psi: float
    drifted: bool
    bin_counts_baseline: tuple[int, ...]
    bin_counts_current: tuple[int, ...]


@dataclass(frozen=True)
class ConceptDriftReport:
    accuracy_drop: float
    drifted: bool
    diagnosis: str


def detect_data_drift(
    baseline_scores: list[float],
    current_scores: list[float],
    *,
    num_bins: int = 5,
    psi_threshold: float = 0.2,
) -> DataDriftReport:
    """Compute Population Stability Index (PSI) across equal-width baseline bins with 1e-6 smoothing."""
    raise NotImplementedError("Implement detect_data_drift")


def detect_concept_drift(
    baseline_pass_rate: float,
    current_pass_rate: float,
    *,
    data_drifted: bool,
    drop_threshold: float = 0.1,
) -> ConceptDriftReport:
    """Detect concept drift and return diagnosis ('data_and_concept_drift', 'concept_drift', 'data_drift_only', or 'healthy')."""
    raise NotImplementedError("Implement detect_concept_drift")
