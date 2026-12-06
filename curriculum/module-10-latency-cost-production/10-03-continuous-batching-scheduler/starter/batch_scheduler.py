from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class InferenceRequest:
    request_id: str
    arrival_ms: float
    prompt_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class EngineConfig:
    prefill_tokens_per_ms: float
    decode_step_ms: float
    max_batch_size: int


@dataclass(frozen=True)
class RequestTiming:
    request_id: str
    ttft_ms: float
    tpot_ms: float
    e2e_ms: float
    finish_ms: float


@dataclass(frozen=True)
class SimulationMetrics:
    scheduler: str
    total_time_ms: float
    avg_ttft_ms: float
    avg_tpot_ms: float
    throughput_tok_per_s: float
    padded_slot_steps: int
    timings: tuple[RequestTiming, ...]


@dataclass(frozen=True)
class SchedulerComparison:
    static: SimulationMetrics
    continuous: SimulationMetrics
    throughput_speedup: float
    avg_ttft_reduction_ms: float
    avg_tpot_reduction_ms: float
    padded_waste_eliminated: int


def simulate_static_batching(
    requests: list[InferenceRequest],
    config: EngineConfig,
) -> SimulationMetrics:
    """Simulate static batching over sorted requests in chunks of config.max_batch_size.

    Raises ValueError on empty requests or invalid config/request bounds.
    """
    raise NotImplementedError("Implement simulate_static_batching")


def simulate_continuous_batching(
    requests: list[InferenceRequest],
    config: EngineConfig,
) -> SimulationMetrics:
    """Simulate iteration-level continuous batching with immediate slot eviction.

    Raises ValueError on empty requests or invalid config/request bounds.
    """
    raise NotImplementedError("Implement simulate_continuous_batching")


def compare_schedulers(
    requests: list[InferenceRequest],
    config: EngineConfig,
) -> SchedulerComparison:
    """Run both static and continuous batching and return comparative speedup metrics."""
    raise NotImplementedError("Implement compare_schedulers")
