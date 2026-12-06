from __future__ import annotations

import math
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
        if prompt_tokens < 0 or completion_tokens < 0 or cost_usd < Decimal("0"):
            raise ValueError("Usage metrics must be non-negative")
        self.prompt_tokens += prompt_tokens
        self.completion_tokens += completion_tokens
        self.cost_usd += cost_usd

    def set_attribute(self, key: str, value: str) -> None:
        self.attributes[key] = value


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
        active_id = trace_id or self._next_id("trace")
        trace_token = _ACTIVE_TRACE_ID.set(active_id)
        stack_token = _SPAN_STACK.set(())
        try:
            yield active_id
        finally:
            _SPAN_STACK.reset(stack_token)
            _ACTIVE_TRACE_ID.reset(trace_token)

    @contextmanager
    def span(
        self,
        name: str,
        *,
        kind: str = "internal",
        attributes: dict[str, str] | None = None,
    ) -> Iterator[SpanHandle]:
        trace_id = _ACTIVE_TRACE_ID.get()
        if trace_id is None:
            raise RuntimeError("span() must be called inside an active trace()")
        stack = _SPAN_STACK.get()
        parent_span_id = stack[-1] if stack else None
        span_id = self._next_id("span")
        stack_token = _SPAN_STACK.set((*stack, span_id))

        handle = SpanHandle(attributes=attributes)
        start_ms = self._clock_ms()
        status = "OK"
        error_type: str | None = None
        try:
            yield handle
        except Exception as exc:
            status = "ERROR"
            error_type = type(exc).__name__
            raise
        finally:
            end_ms = self._clock_ms()
            _SPAN_STACK.reset(stack_token)
            self.spans.append(
                SpanRecord(
                    trace_id=trace_id,
                    span_id=span_id,
                    parent_span_id=parent_span_id,
                    name=name,
                    kind=kind,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    duration_ms=round(max(0.0, end_ms - start_ms), 4),
                    status=status,
                    prompt_tokens=handle.prompt_tokens,
                    completion_tokens=handle.completion_tokens,
                    cost_usd=handle.cost_usd,
                    attributes=dict(handle.attributes),
                    error_type=error_type,
                )
            )

    def spans_for_trace(self, trace_id: str) -> list[SpanRecord]:
        return [s for s in self.spans if s.trace_id == trace_id]

    def summarize_trace(self, trace_id: str) -> TraceMetrics:
        trace_spans = self.spans_for_trace(trace_id)
        if not trace_spans:
            raise KeyError(f"Unknown trace_id={trace_id!r}")
        total_latency = round(
            max(s.end_ms for s in trace_spans) - min(s.start_ms for s in trace_spans),
            4,
        )
        return TraceMetrics(
            trace_id=trace_id,
            span_count=len(trace_spans),
            error_count=sum(1 for s in trace_spans if s.status == "ERROR"),
            total_prompt_tokens=sum(s.prompt_tokens for s in trace_spans),
            total_completion_tokens=sum(s.completion_tokens for s in trace_spans),
            total_cost_usd=sum((s.cost_usd for s in trace_spans), Decimal("0")),
            total_latency_ms=total_latency,
        )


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


def _bin_counts(values: list[float], min_val: float, max_val: float, num_bins: int) -> list[int]:
    counts = [0] * num_bins
    if min_val == max_val:
        for val in values:
            idx = num_bins - 1 if val > max_val else 0
            counts[idx] += 1
        return counts
    width = (max_val - min_val) / num_bins
    for val in values:
        raw_idx = int((val - min_val) / width)
        idx = min(num_bins - 1, max(0, raw_idx))
        counts[idx] += 1
    return counts


def detect_data_drift(
    baseline_scores: list[float],
    current_scores: list[float],
    *,
    num_bins: int = 5,
    psi_threshold: float = 0.2,
) -> DataDriftReport:
    if not baseline_scores or not current_scores:
        raise ValueError("baseline_scores and current_scores must not be empty")
    if num_bins < 2:
        raise ValueError("num_bins must be >= 2")
    if psi_threshold <= 0.0:
        raise ValueError("psi_threshold must be > 0.0")

    min_val = min(baseline_scores)
    max_val = max(baseline_scores)
    base_counts = _bin_counts(baseline_scores, min_val, max_val, num_bins)
    curr_counts = _bin_counts(current_scores, min_val, max_val, num_bins)

    eps = 1e-6
    n_base = len(baseline_scores)
    n_curr = len(current_scores)
    psi = 0.0
    for b_cnt, c_cnt in zip(base_counts, curr_counts, strict=True):
        base_p = max(b_cnt / n_base, eps)
        curr_p = max(c_cnt / n_curr, eps)
        psi += (curr_p - base_p) * math.log(curr_p / base_p)

    psi_rounded = round(psi, 4)
    return DataDriftReport(
        psi=psi_rounded,
        drifted=(psi_rounded >= psi_threshold),
        bin_counts_baseline=tuple(base_counts),
        bin_counts_current=tuple(curr_counts),
    )


def detect_concept_drift(
    baseline_pass_rate: float,
    current_pass_rate: float,
    *,
    data_drifted: bool,
    drop_threshold: float = 0.1,
) -> ConceptDriftReport:
    if not (0.0 <= baseline_pass_rate <= 1.0) or not (0.0 <= current_pass_rate <= 1.0):
        raise ValueError("pass rates must be in [0.0, 1.0]")
    if drop_threshold <= 0.0:
        raise ValueError("drop_threshold must be > 0.0")

    drop = round(baseline_pass_rate - current_pass_rate, 4)
    drifted = drop >= drop_threshold
    if drifted and data_drifted:
        diagnosis = "data_and_concept_drift"
    elif drifted:
        diagnosis = "concept_drift"
    elif data_drifted:
        diagnosis = "data_drift_only"
    else:
        diagnosis = "healthy"
    return ConceptDriftReport(accuracy_drop=drop, drifted=drifted, diagnosis=diagnosis)
