import password_auth
import pytest
from password_auth import authenticate_user, hash_password, verify_password


def test_hash_and_verify_scrypt_format() -> None:
    encoded = hash_password("correct-horse-99")
    parts = encoded.split("$")
    assert len(parts) == 6
    assert parts[:4] == ["scrypt", "16384", "8", "1"]
    assert verify_password("correct-horse-99", encoded) is True
    assert verify_password("wrong-pass-99", encoded) is False


def test_hash_password_validation_and_salts() -> None:
    h1 = hash_password("same-pass-123")
    h2 = hash_password("same-pass-123")
    assert h1 != h2
    with pytest.raises(ValueError):
        hash_password("short")
    with pytest.raises(ValueError):
        hash_password("        ")
    with pytest.raises(ValueError):
        hash_password("valid-password-123", salt=b"too-short")
    fixed_salt = b"0123456789abcdef"
    assert hash_password("valid-password-123", salt=fixed_salt) == hash_password(
        "valid-password-123", salt=fixed_salt
    )


def test_malformed_hashes_fail_closed_and_dummy_hash_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    assert verify_password("anything-here", "bcrypt$12$abcdef$123456") is False
    assert verify_password("anything-here", "scrypt$notint$8$1$aa$bb") is False
    assert verify_password("anything-here", "scrypt$16384$8$1$aa") is False

    dummy = hash_password("dummy-calibration-secret")
    alice_hash = hash_password("alice-secret-key")
    calls: list[str] = []
    real_verify = password_auth.verify_password

    def spy_verify(pw: str, stored: str) -> bool:
        calls.append(stored)
        return real_verify(pw, stored)

    monkeypatch.setattr(password_auth, "verify_password", spy_verify)
    users = {"alice": alice_hash}
    assert authenticate_user("alice", "alice-secret-key", users, dummy) is True
    assert authenticate_user("ghost", "alice-secret-key", users, dummy) is False
    assert dummy in calls
