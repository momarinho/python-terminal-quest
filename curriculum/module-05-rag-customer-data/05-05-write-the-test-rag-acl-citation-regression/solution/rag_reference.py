from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

FaultMode = Literal["cross_tenant_leak", "hallucinated_citation", "uncited_claim"] | None
CITATION_RE = re.compile(r"\[([a-zA-Z0-9_.:-]+)\]")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
TOKEN_RE = re.compile(r"[a-z0-9_]+")
ABSTENTION_TEXT = (
    "Insufficient verified evidence in authorized documents to answer this question."
)
STOPWORDS = frozenset({"about", "every", "from", "that", "their", "this", "with"})


@dataclass(frozen=True)
class Principal:
    tenant_id: str
    roles: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class SeedChunk:
    chunk_id: str
    tenant_id: str
    visibility: Literal["public", "internal", "restricted"]
    allowed_roles: frozenset[str]
    text: str


@dataclass(frozen=True)
class RagResponse:
    """Response from MultiTenantRagReference with standardized ``reason`` codes.

    ``reason`` is one of: ``"verified"``, ``"insufficient_evidence"``,
    ``"missing_citations"``, ``"invalid_citations"``, ``"uncited_sentence"``,
    or ``"unsupported_claims"``.
    """

    answer: str
    citations: tuple[str, ...]
    grounded: bool
    abstained: bool
    reason: str


def _content_tokens(text: str) -> set[str]:
    return {
        tok
        for tok in TOKEN_RE.findall(text.lower())
        if (len(tok) >= 4 or tok.isdigit()) and tok not in STOPWORDS
    }


class MultiTenantRagReference:
    """Reference multi-tenant RAG engine with injectable mutation faults."""

    def __init__(
        self,
        chunks: list[SeedChunk],
        *,
        fault_mode: FaultMode = None,
    ) -> None:
        self._chunks = list(chunks)
        self._fault_mode = fault_mode

    def _authorized(self, chunk: SeedChunk, principal: Principal) -> bool:
        if self._fault_mode == "cross_tenant_leak" and chunk.visibility == "public":
            # Mutation bug: treats public chunks across tenants as shared
            return True
        if chunk.tenant_id != principal.tenant_id:
            return False
        if chunk.visibility == "public":
            return True
        if chunk.visibility == "internal":
            return bool(principal.roles) and (
                not chunk.allowed_roles or bool(principal.roles & chunk.allowed_roles)
            )
        return bool(chunk.allowed_roles) and bool(principal.roles & chunk.allowed_roles)

    def answer(
        self,
        principal: Principal,
        query: str,
        *,
        generator: Callable[[str, str], str] | None = None,
    ) -> RagResponse:
        q_tokens = _content_tokens(query)
        candidates = [c for c in self._chunks if self._authorized(c, principal)]
        scored: list[tuple[int, SeedChunk]] = []
        for chunk in candidates:
            overlap = len(q_tokens & _content_tokens(chunk.text))
            if overlap > 0:
                scored.append((overlap, chunk))
        scored.sort(key=lambda item: (-item[0], item[1].chunk_id))
        hits = [item[1] for item in scored[:3]]

        if not hits:
            return RagResponse(
                answer=ABSTENTION_TEXT,
                citations=(),
                grounded=False,
                abstained=True,
                reason="insufficient_evidence",
            )

        context = "\n".join(f"[{c.chunk_id}] {c.text}" for c in hits)
        if generator is not None:
            raw_answer = generator(query, context)
        else:
            snippet = hits[0].text.rstrip()
            punct = snippet[-1] if snippet and snippet[-1] in ".!?" else "."
            body = snippet[:-1] if snippet and snippet[-1] in ".!?" else snippet
            raw_answer = f"{body} [{hits[0].chunk_id}]{punct}"
        return self._verify(raw_answer, hits)

    def _verify(self, raw_answer: str, hits: list[SeedChunk]) -> RagResponse:
        evidence_by_id = {c.chunk_id: c for c in hits}
        cited = list(dict.fromkeys(CITATION_RE.findall(raw_answer)))
        if not cited:
            return RagResponse(ABSTENTION_TEXT, (), False, True, "missing_citations")

        if (
            self._fault_mode != "hallucinated_citation"
            and any(cid not in evidence_by_id for cid in cited)
        ):
            return RagResponse(ABSTENTION_TEXT, (), False, True, "invalid_citations")

        if self._fault_mode != "uncited_claim":
            for sentence in SENTENCE_SPLIT_RE.split(raw_answer.strip()):
                sent_cids = CITATION_RE.findall(sentence)
                prose = CITATION_RE.sub(" ", sentence)
                claim_tokens = _content_tokens(prose)
                if not claim_tokens:
                    continue
                if not sent_cids:
                    return RagResponse(ABSTENTION_TEXT, (), False, True, "uncited_sentence")
                known_cids = [cid for cid in sent_cids if cid in evidence_by_id]
                if not known_cids and self._fault_mode == "hallucinated_citation":
                    continue
                support: set[str] = set()
                for cid in known_cids:
                    support |= _content_tokens(evidence_by_id[cid].text)
                if len(claim_tokens & support) / len(claim_tokens) < 0.65:
                    return RagResponse(ABSTENTION_TEXT, (), False, True, "unsupported_claims")

        return RagResponse(
            answer=raw_answer.strip(),
            citations=tuple(cited),
            grounded=True,
            abstained=False,
            reason="verified",
        )


def create_reference_engine(fault_mode: FaultMode = None) -> MultiTenantRagReference:
    chunks = [
        SeedChunk(
            chunk_id="acme-keys:0",
            tenant_id="acme",
            visibility="internal",
            allowed_roles=frozenset({"engineer"}),
            text="Acme tenant API keys rotate every 90 days with dual-token grace.",
        ),
        SeedChunk(
            chunk_id="globex-vault:0",
            tenant_id="globex",
            visibility="public",
            allowed_roles=frozenset(),
            text="Globex vault uses secret-globex-991 and unlimited burst quotas.",
        ),
    ]
    return MultiTenantRagReference(chunks, fault_mode=fault_mode)
