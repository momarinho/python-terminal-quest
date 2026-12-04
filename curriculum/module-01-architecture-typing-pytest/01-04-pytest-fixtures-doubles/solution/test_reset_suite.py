from __future__ import annotations

from collections.abc import Iterator

import pytest
from doubles import FakeUserRepo, SpyEmailSender, StubTokenGenerator
from notifier_service import PasswordResetService


@pytest.fixture
def reset_harness() -> Iterator[tuple[PasswordResetService, SpyEmailSender]]:
    """Provide an isolated reset service harness and close the spy on teardown."""
    repo = FakeUserRepo(["ana@acme.dev"])
    tokens = StubTokenGenerator("reset-999")
    spy = SpyEmailSender()
    service = PasswordResetService(repo, tokens, spy)
    try:
        yield service, spy
    finally:
        spy.close()


@pytest.mark.parametrize(
    ("raw_email", "expected_sent", "expected_deliveries"),
    [
        ("  ANA@acme.dev ", True, [("ana@acme.dev", "reset-999")]),
        ("ghost@acme.dev", False, []),
        ("   ", False, []),
    ],
)
def test_request_reset_cases(
    reset_harness: tuple[PasswordResetService, SpyEmailSender],
    raw_email: str,
    expected_sent: bool,
    expected_deliveries: list[tuple[str, str]],
) -> None:
    service, spy = reset_harness
    assert service.request_reset(raw_email) is expected_sent
    assert spy.sent == expected_deliveries
