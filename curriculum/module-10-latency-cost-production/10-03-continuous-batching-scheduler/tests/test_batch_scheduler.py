import pytest
from batch_scheduler import (
    EngineConfig,
    InferenceRequest,
    compare_schedulers,
    simulate_continuous_batching,
    simulate_static_batching,
)


def test_mixed_length_requests_favor_continuous_batching() -> None:
    config = EngineConfig(
        prefill_tokens_per_ms=10.0,
        decode_step_ms=20.0,
        max_batch_size=2,
    )
    requests = [
        InferenceRequest("r1", arrival_ms=0.0, prompt_tokens=100, output_tokens=10),
        InferenceRequest("r2", arrival_ms=0.0, prompt_tokens=100, output_tokens=100),
        InferenceRequest("r3", arrival_ms=0.0, prompt_tokens=100, output_tokens=10),
        InferenceRequest("r4", arrival_ms=0.0, prompt_tokens=100, output_tokens=10),
    ]

    comp = compare_schedulers(requests, config)
    assert comp.static.padded_slot_steps == 90
    assert comp.continuous.padded_slot_steps == 0
    assert comp.padded_waste_eliminated == 90
    assert comp.throughput_speedup > 1.0
    assert comp.avg_ttft_reduction_ms > 0.0
    assert comp.avg_tpot_reduction_ms > 0.0


def test_staggered_arrivals_continuous_admits_without_waiting() -> None:
    config = EngineConfig(
        prefill_tokens_per_ms=20.0,
        decode_step_ms=10.0,
        max_batch_size=2,
    )
    requests = [
        InferenceRequest("a", arrival_ms=0.0, prompt_tokens=200, output_tokens=5),
        InferenceRequest("b", arrival_ms=50.0, prompt_tokens=200, output_tokens=5),
    ]
    static = simulate_static_batching(requests, config)
    cont = simulate_continuous_batching(requests, config)

    # Static waits until b arrives at 50ms before prefilling a; continuous prefills a at t=0.
    a_static = next(t for t in static.timings if t.request_id == "a")
    a_cont = next(t for t in cont.timings if t.request_id == "a")
    assert a_cont.ttft_ms < a_static.ttft_ms
    assert a_cont.ttft_ms == 10.0


def test_invalid_inputs_raise_value_error() -> None:
    valid_cfg = EngineConfig(prefill_tokens_per_ms=10.0, decode_step_ms=10.0, max_batch_size=2)
    with pytest.raises(ValueError):
        simulate_static_batching([], valid_cfg)
    with pytest.raises(ValueError):
        simulate_continuous_batching(
            [InferenceRequest("bad", arrival_ms=-1.0, prompt_tokens=10, output_tokens=10)],
            valid_cfg,
        )
    with pytest.raises(ValueError):
        simulate_continuous_batching(
            [InferenceRequest("ok", arrival_ms=0.0, prompt_tokens=10, output_tokens=10)],
            EngineConfig(prefill_tokens_per_ms=0.0, decode_step_ms=10.0, max_batch_size=2),
        )
