import pytest
from tokenizer import BPETokenizer, ContextBudgetError, estimate_token_budget


def test_bpe_train_merges_most_frequent_pairs_and_breaks_ties() -> None:
    corpus = "low low low low low lower lower newest newest newest newest newest newest widest widest widest"
    tok = BPETokenizer.train(corpus, vocab_size=20)

    assert tok.vocab["<unk>"] == 0
    assert len(tok.vocab) <= 20
    assert tok.merges[0] == ("e", "s")
    assert tok.merges[1] == ("es", "t")


def test_bpe_encode_decode_roundtrip_and_unknown_tokens() -> None:
    corpus = "alpha beta alpha gamma"
    tok = BPETokenizer.train(corpus, vocab_size=18)

    ids = tok.encode("alpha beta")
    assert len(ids) > 0
    assert tok.decode(ids) == "alpha beta"
    assert tok.encode("   ") == []

    unk_ids = tok.encode("zebra")
    assert tok.unk_id in unk_ids


def test_bpe_train_rejects_too_small_vocab() -> None:
    with pytest.raises(ValueError):
        BPETokenizer.train("abc", vocab_size=2)


def test_estimate_token_budget_fits_and_strict_overflow() -> None:
    tok = BPETokenizer.train("hello world hello", vocab_size=14)
    prompt = "hello world"
    prompt_len = tok.count_tokens(prompt)

    ok = estimate_token_budget(tok, prompt, max_completion_tokens=4, max_context_tokens=prompt_len + 10)
    assert ok.fits is True
    assert ok.prompt_tokens == prompt_len
    assert ok.total_reserved_tokens == prompt_len + 4
    assert ok.remaining_tokens == 6

    overflow = estimate_token_budget(tok, prompt, max_completion_tokens=8, max_context_tokens=prompt_len + 4)
    assert overflow.fits is False
    assert overflow.remaining_tokens == -4

    with pytest.raises(ContextBudgetError):
        estimate_token_budget(
            tok,
            prompt,
            max_completion_tokens=8,
            max_context_tokens=prompt_len + 4,
            strict=True,
        )

    with pytest.raises(ValueError):
        estimate_token_budget(tok, prompt, max_completion_tokens=-1, max_context_tokens=10)
