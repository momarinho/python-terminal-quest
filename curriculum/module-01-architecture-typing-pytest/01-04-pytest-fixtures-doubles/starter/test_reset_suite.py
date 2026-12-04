from __future__ import annotations

from collections.abc import Iterator

import pytest
from doubles import FakeUserRepo, SpyEmailSender, StubTokenGenerator
from notifier_service import PasswordResetService


@pytest.fixture
def reset_harness() -> Iterator[tuple[PasswordResetService, SpyEmailSender]]:
    """Yield (service, spy) and close the spy in teardown."""
    _ = (FakeUserRepo, StubTokenGenerator, SpyEmailSender, PasswordResetService)
    raise NotImplementedError("Yield (PasswordResetService, SpyEmailSender) and close spy on teardown")
    yield  # type: ignore[unreachable]


@pytest.mark.parametrize(
    ("raw_email", "expected_sent"),
    [
        ("  ANA@acme.dev ", True),
    ],
)
def test_request_reset_cases(
    reset_harness: tuple[PasswordResetService, SpyEmailSender],
    raw_email: str,
    expected_sent: bool,
) -> None:
    _ = (reset_harness, raw_email, expected_sent)
    raise NotImplementedError("Add parametrized cases for valid, unknown, and blank emails")
