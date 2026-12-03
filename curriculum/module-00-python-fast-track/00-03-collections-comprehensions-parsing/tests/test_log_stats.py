import pytest
from log_stats import RollingLatencyWindow, summarize_service_errors


def test_summarize_service_errors() -> None:
    lines = [
        "level=INFO service=gateway path=/health",
        "level=ERROR service=billing err=timeout",
        "level=error service=auth err=jwt_expired",
        "level=ERROR service=billing err=db_lock",
        "malformed line without fields",
    ]
    res = summarize_service_errors(lines, top_k=1)
    assert res["unique_services"] == ["auth", "billing", "gateway"]
    assert res["error_counts"] == {"billing": 2, "auth": 1}
    assert res["top_error_services"] == [("billing", 2)]

    with pytest.raises(ValueError):
        summarize_service_errors(lines, top_k=0)


def test_rolling_latency_window() -> None:
    win = RollingLatencyWindow(maxlen=3)
    assert win.average() == 0.0
    for val in (10.0, 20.0, 30.0, 40.0):
        win.record(val)
    assert win.snapshot() == [20.0, 30.0, 40.0]
    assert win.average() == 30.0

    with pytest.raises(ValueError):
        RollingLatencyWindow(0)
    with pytest.raises(ValueError):
        win.record(-1.0)
