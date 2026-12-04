## Concept: `pytest` Engineering & Pure-Python Test Doubles

While Python's stdlib ships `unittest` (xUnit class boilerplate) and `doctest` (inline docstring examples), **`pytest`** is the industry standard thanks to plain `assert` introspection, composable `@pytest.fixture`s with `yield` teardown, and `@pytest.mark.parametrize`.

### Pure-Python Test Doubles (`Fake`, `Stub`, `Spy`) Over Fragile Mocks
Overusing `unittest.mock.patch` couples tests to internal import paths. Inject `Protocol` ports and test with crisp in-memory doubles:
* **Fake:** Working lightweight implementation (e.g., `dict`/`set`-backed `FakeUserRepo`).
* **Stub:** Returns canned answers (`StubTokenGenerator`).
* **Spy:** Records outbound calls so tests assert side effects (`SpyEmailSender.sent`) and manages cleanup lifecycle (`close()`).

### `@pytest.fixture` with `yield` Teardown & `@pytest.mark.parametrize`
Use generator fixtures (`yield`) when a test dependency needs deterministic cleanup after each test—even if an assertion fails inside the test body:

```python
@pytest.fixture
def audit_session() -> Iterator[AuditSpy]:
    spy = AuditSpy()
    try:
        yield spy
    finally:
        spy.close()

@pytest.mark.parametrize(
    ("raw_actor", "accepted"),
    [("  Admin ", True), ("", False)],
)
def test_actor_check(audit_session: AuditSpy, raw_actor: str, accepted: bool) -> None:
    assert check_actor(raw_actor, audit_session) is accepted
```

### Challenge & Contracts
Complete `notifier_service.py`, `doubles.py`, and a real pytest suite in `test_reset_suite.py`:

1. **`notifier_service.py` -> `PasswordResetService(users, tokens, mailer)`:**
   * `request_reset(self, email: str) -> bool`: normalize `email` via `.strip().lower()`. If blank or `not self.users.exists(normalized)`, return `False` **without** calling `tokens.next_token()` or `mailer.send(...)`. Otherwise fetch a token via `tokens.next_token()`, call `mailer.send(normalized, token)`, and return `True`.
2. **`doubles.py`:**
   * `FakeUserRepo(emails: list[str] | None = None)`: stores normalized emails (`.strip().lower()`); `exists(self, email: str) -> bool` performs stripped, case-insensitive lookup.
   * `StubTokenGenerator(fixed_token: str = "tok-fixed")`: `next_token(self) -> str` returns `self.fixed_token`.
   * `SpyEmailSender`: maintains `self.sent: list[tuple[str, str]] = []` and `self.closed: bool = False`. `send(self, to: str, token: str)` raises `RuntimeError` if `self.closed` is `True`, otherwise appends `(to, token)` to `self.sent`. `close(self) -> None` clears `self.sent` and sets `self.closed = True`.
3. **`test_reset_suite.py`:**
   * Define a `@pytest.fixture` generator function (e.g., `reset_harness()`) that builds `FakeUserRepo(["ana@acme.dev"])`, `StubTokenGenerator("reset-999")`, `SpyEmailSender()`, and `PasswordResetService`, `yield`s `(service, spy)`, and invokes `spy.close()` during teardown after `yield` (inside `try ... finally:`).
   * Write at least one `@pytest.mark.parametrize` test using that fixture with **at least 3 cases**: a mixed-case/whitespace-padded existing user (`"  ANA@acme.dev "`), an unknown user (`"ghost@acme.dev"`), and a blank email (`"   "`). Assert both the `bool` return value and `spy.sent` so regressions (emailing unknown users, skipping normalization, or skipping `mailer.send`) fail the suite.
