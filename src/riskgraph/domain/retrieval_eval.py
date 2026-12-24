"""Chunk-independent retrieval scoring and the lexical rankers the benchmark compares."""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import log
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
    source_sha256: str | None = None
    page: int | None = None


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


def bm25_scores(query: Iterable[str], counts: Mapping[str, Counter], eligible_ids: Iterable[str],
                k1: float = 1.2, b: float = 0.75) -> dict[str, float]:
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
    return scores


def bm25(query: Iterable[str], counts: Mapping[str, Counter], eligible_ids: Iterable[str]) -> list[str]:
    scores = bm25_scores(query, counts, eligible_ids)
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


def contiguous_texts(chunks: Iterable[Chunk]) -> dict[str, list[str]]:
    """Join only contiguous windows. Compare overlaps before removing whitespace."""
    texts, sections = defaultdict(list), defaultdict(list)
    for item in chunks:
        if item.start is None or item.start < 0:
            texts[item.document_id].append(_squash(item.text))
        else:
            sections[item.document_id, item.published_at, item.source_sha256, item.page, item.section].append(item)
    for (document_id, *_), windows in sections.items():
        start, joined = 0, ""
        for window in sorted(windows, key=lambda item: (item.start, item.id)):
            offset = window.start - start
            overlap = min(len(joined) - offset, len(window.text))
            if overlap < 0 or joined[offset:offset + overlap] != window.text[:overlap]:
                if joined:
                    texts[document_id].append(_squash(joined))
                start, joined = window.start, window.text
            else:
                joined += window.text[overlap:]
        texts[document_id].append(_squash(joined))
    return texts


def covered(need: Need, chunks: Iterable[Chunk]) -> bool:
    """A need is met when one alternative quote appears whole, ignoring whitespace, in its document."""
    texts = contiguous_texts(chunks)
    return any(_squash(quote) in text for document_id, quote in need if quote.strip()
               for text in texts.get(document_id, ()))


def recall(gold: Sequence[Need], ranked: Sequence[Chunk], k: int) -> float | None:
    if not gold:
        return None
    return sum(covered(need, ranked[:k]) for need in gold) / len(gold)


def precision_counts(ranked: Sequence[str], judgments: Mapping[str, str | None], k: int) -> tuple[int, int]:
    """Distinct relevant groups and unresolved slots. A judged irrelevant passage maps to None."""
    ids = set(ranked[:k])
    groups = {judgments[i] for i in ids if i in judgments and judgments[i] is not None}
    return len(groups), len(ids.difference(judgments))


def reciprocal_rank(gold: Sequence[Need], ranked: Sequence[Chunk], k: int) -> float:
    for rank, item in enumerate(ranked[:k], 1):
        if any(covered(need, [item]) for need in gold):
            return 1 / rank
    return 0.0
