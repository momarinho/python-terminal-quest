import pytest
from warmup import mint_api_token, tokens_match


def test_mint_api_token_entropy_and_uniqueness() -> None:
    tok_a = mint_api_token(24)
    tok_b = mint_api_token(24)
    assert len(tok_a) >= 24
    assert tok_a != tok_b


def test_mint_api_token_rejects_short_entropy() -> None:
    with pytest.raises(ValueError):
        mint_api_token(12)


def test_tokens_match_handles_blank_and_valid_tokens() -> None:
    assert tokens_match(" secret-abc ", "secret-abc") is True
    assert tokens_match("secret-abc", "secret-xyz") is False
    assert tokens_match("", "") is False
    assert tokens_match("   ", "abc") is False
