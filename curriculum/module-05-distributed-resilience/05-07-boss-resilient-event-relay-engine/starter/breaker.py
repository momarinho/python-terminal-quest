from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Literal, TypeVar

T = TypeVar("T")
CircuitState = Literal["CLOSED", "OPEN", "HALF_OPEN"]


class CircuitOpenError(RuntimeError):
    """Raised when the circuit breaker is OPEN or HALF_OPEN probe slots are exhausted."""


class CircuitBreaker:
    def __init__(
        self,
        failure_threshold: int = 2,
        recovery_timeout: float = 10.0,
        half_open_max_calls: int = 1,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        if recovery_timeout < 0:
            raise ValueError("recovery_timeout must be >= 0")
        if half_open_max_calls < 1:
            raise ValueError("half_open_max_calls must be >= 1")
        self._failure_threshold = failure_threshold
        self._recovery_timeout = recovery_timeout
        self._half_open_max_calls = half_open_max_calls
        self._clock = clock
        self._lock = threading.Lock()
        self._state: CircuitState = "CLOSED"
        self._failure_count = 0
        self._opened_at = 0.0
        self._half_open_in_flight = 0
        self._generation = 0

    @property
    def state(self) -> CircuitState:
        # TODO: Return current state under lock, advancing OPEN -> HALF_OPEN after recovery_timeout
        raise NotImplementedError("TODO: implement CircuitBreaker.state")

    def call(self, fn: Callable[[], T]) -> T:
        # TODO: Guard call with thread-safe CLOSED -> OPEN -> HALF_OPEN machine, releasing lock before fn()
        raise NotImplementedError("TODO: implement CircuitBreaker.call")
