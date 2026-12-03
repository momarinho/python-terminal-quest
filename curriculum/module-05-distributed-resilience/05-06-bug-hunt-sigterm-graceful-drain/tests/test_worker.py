from __future__ import annotations

import os
import signal
import threading
import time

from worker import GracefulWorker, InMemoryJobQueue, ResourceHandle


def test_sigterm_drains_fast_in_flight_job_and_stops_claiming_more() -> None:
    queue = InMemoryJobQueue()
    queue.enqueue("job-1")
    queue.enqueue("job-2")
    queue.enqueue("job-3")
    resource = ResourceHandle()
    started_two = threading.Event()

    def handler(job: dict[str, object]) -> None:
        if job["id"] == "job-2":
            started_two.set()
            time.sleep(0.03)

    worker = GracefulWorker(queue, handler, resource, drain_timeout_sec=0.25)
    prev = signal.getsignal(signal.SIGUSR1)
    worker.install_signal_handlers(signal.SIGUSR1)

    def _send_sig() -> None:
        started_two.wait(timeout=1.0)
        os.kill(os.getpid(), signal.SIGUSR1)

    trigger = threading.Thread(target=_send_sig, daemon=True)
    trigger.start()

    try:
        summary = worker.run()
    finally:
        signal.signal(signal.SIGUSR1, prev)

    assert summary == {"completed": 2, "requeued": 0, "closed": 1}
    assert queue.status_of("job-1") == "COMPLETED"
    assert queue.status_of("job-2") == "COMPLETED"
    assert queue.status_of("job-3") == "PENDING"
    assert resource.closed is True
    assert resource.close_calls == 1


def test_drain_timeout_requeues_slow_job_safely_and_closes_once() -> None:
    queue = InMemoryJobQueue()
    queue.enqueue("slow-job")
    queue.enqueue("queued-next")
    resource = ResourceHandle()
    started = threading.Event()

    def slow_handler(_job: dict[str, object]) -> None:
        started.set()
        time.sleep(0.40)

    worker = GracefulWorker(queue, slow_handler, resource, drain_timeout_sec=0.03)

    def _trigger_stop() -> None:
        started.wait(timeout=1.0)
        worker.request_shutdown()

    threading.Thread(target=_trigger_stop, daemon=True).start()
    summary = worker.run()

    assert summary == {"completed": 0, "requeued": 1, "closed": 1}
    assert queue.status_of("slow-job") == "PENDING"
    assert queue.status_of("queued-next") == "PENDING"
    assert resource.closed is True
    assert resource.close_calls == 1


def test_handler_failure_requeues_job_and_guarantees_single_close() -> None:
    queue = InMemoryJobQueue()
    queue.enqueue("job-ok")
    queue.enqueue("job-boom")
    resource = ResourceHandle()

    def failing_handler(job: dict[str, object]) -> None:
        if job["id"] == "job-boom":
            raise RuntimeError("transient db error")

    worker = GracefulWorker(queue, failing_handler, resource, drain_timeout_sec=0.10)
    summary = worker.run()

    assert summary == {"completed": 1, "requeued": 1, "closed": 1}
    assert queue.status_of("job-ok") == "COMPLETED"
    assert queue.status_of("job-boom") == "PENDING"
    assert resource.closed is True
    assert resource.close_calls == 1

    # Calling run() again after shutdown stops immediately without double-closing resource
    worker.request_shutdown()
    second = worker.run()
    assert second == {"completed": 0, "requeued": 0, "closed": 1}
    assert resource.close_calls == 1
