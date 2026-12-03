## Write the Test: FastAPI Production Regression Suite

In this `WRITE_THE_TEST` stage, you act as the **QA / Staff Reviewer** writing regression tests in `test_regression.py` against the reference FastAPI service in `app_reference.py`.

Our test harness executes every `test_*` function in your `test_regression.py` against **both**:
1. The **fixed app** (`fault_mode=None`) — your tests **must pass** (zero false positives).
2. Two **mutation variants** (`fault_mode="context_leak"` and `fault_mode="rfc9457_leak"`) — your tests **must fail** on each bug to prove you actually reproduced both production incidents.

### Contract (`test_regression.py`)
Write functions accepting `app_factory: Callable[[], FastAPI]` using `fastapi.testclient.TestClient`:

1. **`test_request_id_does_not_leak_across_requests(app_factory: Callable[[], FastAPI]) -> None`:**
   * Inspect `app_reference.py`: when a request includes `X-Request-ID` (e.g., `"req-leak-42"`) and hits `GET /orders/crash`, the unhandled exception triggers the `500` handler.
   * Send a subsequent request **without** `X-Request-ID` (`GET /orders/ok`) on `TestClient(app_factory(), raise_server_exceptions=False)`.
   * Assert `GET /orders/ok` returns HTTP `200`, echoes a **fresh** non-empty `X-Request-ID` header and JSON `request_id` field that do **not** equal `"req-leak-42"`.

2. **`test_rfc9457_problem_detail_and_no_secret_leak(app_factory: Callable[[], FastAPI]) -> None`:**
   * Call `GET /orders/crash` with `TestClient(app_factory(), raise_server_exceptions=False)`.
   * Assert status code is `500`, `content-type` starts with `"application/problem+json"`, JSON contains RFC 9457 keys (`"type"`, `"title"`, `"status"`, `"detail"`), and internal secrets/DSNs (`"postgres://"`, `"supersecret"`, `"traceback"`) are **absent** from the response text.
