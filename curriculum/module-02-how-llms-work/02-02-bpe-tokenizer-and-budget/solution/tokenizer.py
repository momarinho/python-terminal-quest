from __future__ import annotations

from collections import Counter
from dataclasses import dataclass


class ContextBudgetError(ValueError):
    """Raised when prompt + reserved completion tokens exceed max_context_tokens."""


@dataclass(frozen=True)
class BudgetEstimate:
    """Result of checking a prompt and completion reservation against a context window."""

    prompt_tokens: int
    max_completion_tokens: int
    total_reserved_tokens: int
    remaining_tokens: int
    fits: bool


def _merge_pair_in_word(word: tuple[str, ...], pair: tuple[str, str]) -> tuple[str, ...]:
    merged: list[str] = []
    i = 0
    left, right = pair
    while i < len(word):
        if i < len(word) - 1 and word[i] == left and word[i + 1] == right:
            merged.append(left + right)
            i += 2
        else:
            merged.append(word[i])
            i += 1
    return tuple(merged)


class BPETokenizer:
    """Deterministic subword Byte Pair Encoding (BPE) tokenizer."""

    UNK_TOKEN = "<unk>"
    EOW_TOKEN = "</w>"

    def __init__(
        self,
        merges: list[tuple[str, str]] | None = None,
        vocab: dict[str, int] | None = None,
    ) -> None:
        self.merges: list[tuple[str, str]] = list(merges or [])
        self.vocab: dict[str, int] = dict(vocab or {self.UNK_TOKEN: 0})
        self.unk_id: int = self.vocab.get(self.UNK_TOKEN, 0)
        self.id_to_token: dict[int, str] = {idx: tok for tok, idx in self.vocab.items()}

    @classmethod
    def train(cls, corpus: str, vocab_size: int) -> BPETokenizer:
        """Train a BPE tokenizer on whitespace-split words with '</w>' end-of-word markers."""
        word_counts: Counter[tuple[str, ...]] = Counter(
            tuple([*word, cls.EOW_TOKEN]) for word in corpus.split()
        )
        base_symbols = sorted({sym for word in word_counts for sym in word})
        vocab: dict[str, int] = {cls.UNK_TOKEN: 0}
        for sym in base_symbols:
            if sym not in vocab:
                vocab[sym] = len(vocab)

        if vocab_size < len(vocab):
            raise ValueError(
                f"vocab_size ({vocab_size}) must be >= initial vocabulary size ({len(vocab)})"
            )

        merges: list[tuple[str, str]] = []
        while len(vocab) < vocab_size:
            pair_counts: Counter[tuple[str, str]] = Counter()
            for word, count in word_counts.items():
                for i in range(len(word) - 1):
                    pair_counts[(word[i], word[i + 1])] += count
            if not pair_counts:
                break

            best_pair = min(pair_counts, key=lambda pair: (-pair_counts[pair], pair))
            merges.append(best_pair)
            merged_token = best_pair[0] + best_pair[1]
            if merged_token not in vocab:
                vocab[merged_token] = len(vocab)

            word_counts = Counter(
                {
                    _merge_pair_in_word(word, best_pair): count
                    for word, count in word_counts.items()
                }
            )

        return cls(merges=merges, vocab=vocab)

    def encode(self, text: str) -> list[int]:
        """Encode text into token IDs by applying learned merges in order."""
        if not text.strip():
            return []

        token_ids: list[int] = []
        for raw_word in text.split():
            word: tuple[str, ...] = tuple([*raw_word, self.EOW_TOKEN])
            for pair in self.merges:
                if len(word) < 2:
                    break
                word = _merge_pair_in_word(word, pair)
            for sym in word:
                token_ids.append(self.vocab.get(sym, self.unk_id))
        return token_ids

    def decode(self, token_ids: list[int]) -> str:
        """Decode token IDs back into a whitespace-delimited string."""
        pieces = [self.id_to_token.get(idx, self.UNK_TOKEN) for idx in token_ids]
        return "".join(pieces).replace(self.EOW_TOKEN, " ").strip()

    def count_tokens(self, text: str) -> int:
        """Return the number of tokens produced by encode(text)."""
        return len(self.encode(text))


def estimate_token_budget(
    tokenizer: BPETokenizer,
    prompt: str,
    max_completion_tokens: int,
    max_context_tokens: int,
    *,
    strict: bool = False,
) -> BudgetEstimate:
    """Estimate token usage against max_context_tokens."""
    if max_context_tokens <= 0:
        raise ValueError("max_context_tokens must be > 0")
    if max_completion_tokens < 0:
        raise ValueError("max_completion_tokens must be >= 0")

    prompt_tokens = tokenizer.count_tokens(prompt)
    total_reserved = prompt_tokens + max_completion_tokens
    remaining = max_context_tokens - total_reserved
    fits = remaining >= 0

    if strict and not fits:
        raise ContextBudgetError(
            f"Token budget exceeded: {total_reserved} > {max_context_tokens}"
        )

    return BudgetEstimate(
        prompt_tokens=prompt_tokens,
        max_completion_tokens=max_completion_tokens,
        total_reserved_tokens=total_reserved,
        remaining_tokens=remaining,
        fits=fits,
    )
