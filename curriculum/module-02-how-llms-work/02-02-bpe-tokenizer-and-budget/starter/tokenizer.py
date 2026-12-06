from __future__ import annotations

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
        """Train a BPE tokenizer on whitespace-split words with '</w>' end-of-word markers.

        Initializes vocab with '<unk>' -> 0 followed by sorted unique base symbols.
        Merges the most frequent adjacent pair (ties broken lexicographically) until
        len(vocab) == vocab_size or no pairs remain.
        Raises ValueError if vocab_size < len(initial_vocab).
        """
        raise NotImplementedError("Implement BPETokenizer.train")

    def encode(self, text: str) -> list[int]:
        """Encode text into token IDs by applying learned merges in order.

        Returns [] for empty/whitespace-only text. Unknown symbols map to self.unk_id.
        """
        raise NotImplementedError("Implement BPETokenizer.encode")

    def decode(self, token_ids: list[int]) -> str:
        """Decode token IDs back into a whitespace-delimited string."""
        raise NotImplementedError("Implement BPETokenizer.decode")

    def count_tokens(self, text: str) -> int:
        """Return the number of tokens produced by encode(text)."""
        raise NotImplementedError("Implement BPETokenizer.count_tokens")


def estimate_token_budget(
    tokenizer: BPETokenizer,
    prompt: str,
    max_completion_tokens: int,
    max_context_tokens: int,
    *,
    strict: bool = False,
) -> BudgetEstimate:
    """Estimate token usage against max_context_tokens.

    Raises ValueError if max_context_tokens <= 0 or max_completion_tokens < 0.
    Raises ContextBudgetError when strict=True and total_reserved_tokens > max_context_tokens.
    """
    raise NotImplementedError("Implement estimate_token_budget")
