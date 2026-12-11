"""Chunk-independent retrieval scoring and the lexical rankers the benchmark compares."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import log
import re
from typing import Iterable, Mapping, Sequence

WORD = re.compile(r"[0-9A-Za-z가-힣]+")
HANGUL_OR_OTHER = re.compile(r"[가-힣]+|[0-9A-Za-z]+")
SPACE = re.compile(r"\s+")

Need = Sequence[tuple[str, str]]  # acceptable (document_id, quote) alternatives for one piece of evidence


@dataclass(frozen=True)
class Chunk:
    id: str
    document_id: str
    section: str
    start: int | None  # character offset inside the section; None when unknown
    text: str
    published_at: str


def words(text: str) -> list[str]:
    return [token.lower() for token in WORD.findall(text)]


def bigrams(text: str) -> list[str]:
    """Hangul runs as overlapping character pairs, so particles do not hide a stem; other runs whole."""
    tokens = []
    for run in HANGUL_OR_OTHER.findall(text):
        if "가" <= run[0] <= "힣" and len(run) > 1:
            tokens.extend(run[i:i + 2] for i in range(len(run) - 1))
        else:
            tokens.append(run.lower())
    return tokens


def bm25(query: Iterable[str], counts: Mapping[str, Counter], eligible_ids: Iterable[str],
         k1: float = 1.2, b: float = 0.75) -> list[str]:
    """Okapi BM25 over the eligible documents only, so later documents cannot shift the statistics."""
    pool = list(eligible_ids)
    lengths = {doc: sum(counts[doc].values()) for doc in pool}
    average = sum(lengths.values()) / len(pool) if pool else 0
    scores = defaultdict(float)
    for term in set(query):
        holders = [doc for doc in pool if counts[doc][term]]
        idf = log(1 + (len(pool) - len(holders) + 0.5) / (len(holders) + 0.5))
        for doc in holders:
            tf = counts[doc][term]
            scores[doc] += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * lengths[doc] / average))
    return sorted(scores, key=lambda doc: (-scores[doc], doc))


def rrf(rankings: Iterable[Sequence[str]], k: int = 60) -> list[str]:
    """Reciprocal rank fusion (Cormack et al., 2009) with the usual constant."""
    scores = defaultdict(float)
    for ranking in rankings:
        for rank, item in enumerate(ranking, 1):
            scores[item] += 1 / (k + rank)
    return sorted(scores, key=lambda item: (-scores[item], item))


def eligible(published_at: str, as_of: str) -> bool:
    return published_at <= as_of  # ISO dates; the as-of day itself counts


def _squash(text: str) -> str:
    return SPACE.sub("", text)


def _stitched(chunks: Iterable[Chunk]) -> dict[str, list[str]]:
    """Text per document: each chunk alone, plus retrieved windows of one section joined in offset order."""
    texts, sections = defaultdict(list), defaultdict(list)
    for item in chunks:
        texts[item.document_id].append(_squash(item.text))
        if item.start is not None:
            sections[item.document_id, item.section].append(item)
    for (document_id, _), windows in sections.items():
        joined, end = "", 0
        for window in sorted(windows, key=lambda item: item.start):
            joined += window.text[max(0, end - window.start):]
            end = window.start + len(window.text)
        texts[document_id].append(_squash(joined))
    return texts


def covered(need: Need, chunks: Iterable[Chunk]) -> bool:
    """A need is met when one alternative quote appears whole, ignoring whitespace, in its document."""
    texts = _stitched(chunks)
    return any(_squash(quote) in text for document_id, quote in need for text in texts.get(document_id, ()))


def recall(gold: Sequence[Need], ranked: Sequence[Chunk], k: int) -> float:
    return sum(covered(need, ranked[:k]) for need in gold) / len(gold)


def reciprocal_rank(gold: Sequence[Need], ranked: Sequence[Chunk], k: int) -> float:
    for rank, item in enumerate(ranked[:k], 1):
        if any(covered(need, [item]) for need in gold):
            return 1 / rank
    return 0.0
