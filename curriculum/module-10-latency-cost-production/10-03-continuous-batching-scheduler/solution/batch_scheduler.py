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


@dataclass
class _ActiveSlot:
    request: InferenceRequest
    remaining_tokens: int
    first_token_ms: float


def _validate_and_sort(
    requests: list[InferenceRequest],
    config: EngineConfig,
) -> list[InferenceRequest]:
    if not requests:
        raise ValueError("requests cannot be empty")
    if config.prefill_tokens_per_ms <= 0 or config.decode_step_ms <= 0 or config.max_batch_size < 1:
        raise ValueError("EngineConfig values must be positive")
    for req in requests:
        if req.arrival_ms < 0 or req.prompt_tokens < 1 or req.output_tokens < 1:
            raise ValueError(f"Invalid bounds on request {req.request_id}")
    return sorted(requests, key=lambda r: (r.arrival_ms, r.request_id))


def _summarize_metrics(
    scheduler: str,
    sorted_reqs: list[InferenceRequest],
    timings: list[RequestTiming],
    total_time_ms: float,
    padded_slot_steps: int,
) -> SimulationMetrics:
    n = len(timings)
    avg_ttft = round(sum(t.ttft_ms for t in timings) / n, 4)
    avg_tpot = round(sum(t.tpot_ms for t in timings) / n, 4)
    total_out = sum(r.output_tokens for r in sorted_reqs)
    throughput = round(total_out / (total_time_ms / 1000.0), 4)
    ordered_timings = tuple(sorted(timings, key=lambda t: t.request_id))
    return SimulationMetrics(
        scheduler=scheduler,
        total_time_ms=round(total_time_ms, 4),
        avg_ttft_ms=avg_ttft,
        avg_tpot_ms=avg_tpot,
        throughput_tok_per_s=throughput,
        padded_slot_steps=padded_slot_steps,
        timings=ordered_timings,
    )


def simulate_static_batching(
    requests: list[InferenceRequest],
    config: EngineConfig,
) -> SimulationMetrics:
    """Simulate static batching over sorted requests in chunks of config.max_batch_size."""
    sorted_reqs = _validate_and_sort(requests, config)
    clock_ms = 0.0
    padded_slot_steps = 0
    timings: list[RequestTiming] = []

    for i in range(0, len(sorted_reqs), config.max_batch_size):
        chunk = sorted_reqs[i : i + config.max_batch_size]
        batch_start = max(clock_ms, max(r.arrival_ms for r in chunk))
        prefill_ms = sum(r.prompt_tokens for r in chunk) / config.prefill_tokens_per_ms
        first_token_ms = batch_start + prefill_ms
        max_out = max(r.output_tokens for r in chunk)
        batch_end = first_token_ms + max_out * config.decode_step_ms

        for r in chunk:
            padded_slot_steps += max_out - r.output_tokens
            ttft = first_token_ms - r.arrival_ms
            e2e = batch_end - r.arrival_ms
            tpot = (batch_end - first_token_ms) / r.output_tokens
            timings.append(
                RequestTiming(
                    request_id=r.request_id,
                    ttft_ms=round(ttft, 4),
                    tpot_ms=round(tpot, 4),
                    e2e_ms=round(e2e, 4),
                    finish_ms=round(batch_end, 4),
                )
            )
        clock_ms = batch_end

    total_time_ms = clock_ms - sorted_reqs[0].arrival_ms
    return _summarize_metrics("static", sorted_reqs, timings, total_time_ms, padded_slot_steps)


def simulate_continuous_batching(
    requests: list[InferenceRequest],
    config: EngineConfig,
) -> SimulationMetrics:
    """Simulate iteration-level continuous batching with immediate slot eviction."""
    sorted_reqs = _validate_and_sort(requests, config)
    clock_ms = sorted_reqs[0].arrival_ms
    next_idx = 0
    active: list[_ActiveSlot] = []
    timings: list[RequestTiming] = []

    while next_idx < len(sorted_reqs) or active:
        if not active and next_idx < len(sorted_reqs) and sorted_reqs[next_idx].arrival_ms > clock_ms:
            clock_ms = sorted_reqs[next_idx].arrival_ms

        while (
            len(active) < config.max_batch_size
            and next_idx < len(sorted_reqs)
            and sorted_reqs[next_idx].arrival_ms <= clock_ms
        ):
            req = sorted_reqs[next_idx]
            next_idx += 1
            clock_ms += req.prompt_tokens / config.prefill_tokens_per_ms
            active.append(
                _ActiveSlot(
                    request=req,
                    remaining_tokens=req.output_tokens,
                    first_token_ms=clock_ms,
                )
            )

        clock_ms += config.decode_step_ms
        still_active: list[_ActiveSlot] = []
        for slot in active:
            slot.remaining_tokens -= 1
            if slot.remaining_tokens == 0:
                req = slot.request
                ttft = slot.first_token_ms - req.arrival_ms
                e2e = clock_ms - req.arrival_ms
                tpot = (clock_ms - slot.first_token_ms) / req.output_tokens
                timings.append(
                    RequestTiming(
                        request_id=req.request_id,
                        ttft_ms=round(ttft, 4),
                        tpot_ms=round(tpot, 4),
                        e2e_ms=round(e2e, 4),
                        finish_ms=round(clock_ms, 4),
                    )
                )
            else:
                still_active.append(slot)
        active = still_active

    total_time_ms = clock_ms - sorted_reqs[0].arrival_ms
    return _summarize_metrics("continuous", sorted_reqs, timings, total_time_ms, 0)


def compare_schedulers(
    requests: list[InferenceRequest],
    config: EngineConfig,
) -> SchedulerComparison:
    """Run both static and continuous batching and return comparative speedup metrics."""
    static = simulate_static_batching(requests, config)
    continuous = simulate_continuous_batching(requests, config)
    return SchedulerComparison(
        static=static,
        continuous=continuous,
        throughput_speedup=round(continuous.throughput_tok_per_s / static.throughput_tok_per_s, 4),
        avg_ttft_reduction_ms=round(static.avg_ttft_ms - continuous.avg_ttft_ms, 4),
        avg_tpot_reduction_ms=round(static.avg_tpot_ms - continuous.avg_tpot_ms, 4),
        padded_waste_eliminated=static.padded_slot_steps - continuous.padded_slot_steps,
    )
