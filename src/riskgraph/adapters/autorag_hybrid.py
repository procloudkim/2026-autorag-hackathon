"""Validate the trace returned by AutoRAG's native MinSync hybrid client."""

import json
import os
import subprocess
from itertools import groupby
from math import isclose, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from riskgraph.application.retrieval_comparison import CandidatePool

LIBRARIAN = "@autorag/librarian@2.17.2"
MINSYNC = "0.7.10"
CLIENT = Path(__file__).resolve().parents[3] / "db/scripts/autorag_hybrid.mjs"


def native_hybrid(question: str, pool: CandidatePool, embed, package: Path, binary: Path) -> list[dict]:
    texts = pool.texts
    request = {
        "question": question, "texts": texts,
        "vectors": embed(list(texts.values())).tolist(),
        "query_vector": embed([question], query=True)[0].tolist(),
        "probe": embed(["hello"])[0].tolist(),
    }
    with TemporaryDirectory(prefix="riskgraph-") as folder:
        result = subprocess.run(
            ["node", str(CLIENT), str(package.resolve()), str(binary.resolve())],
            input=json.dumps(request, ensure_ascii=False, allow_nan=False), text=True,
            env={"PATH": os.environ["PATH"], "HOME": folder, "TMPDIR": folder,
                 "RAYON_NUM_THREADS": "1", "TOKIO_WORKER_THREADS": "1"},
            cwd=folder, timeout=60, capture_output=True, check=True,
        )
    return verified_hybrid(json.loads(result.stdout), pool)


def _score(value) -> bool:
    return type(value) in (float, int) and isfinite(value)


def _fusion(hit: dict) -> float:
    return sum(1 / (60 + hit[key]) for key in ("vectorRank", "bm25Rank") if key in hit)


def stable_ranking(native: list[dict]) -> list[dict]:
    """MinSync may permute exact ties on fresh builds. Preserve the native run separately."""
    hits = [hit.copy() for hit in native]
    for channel in ("vector", "bm25"):
        rank, score = channel + "Rank", channel + "Score"
        ordered = sorted((h for h in hits if rank in h), key=lambda h: h[rank])
        for _, tied in groupby(ordered, key=lambda h: h[score]):
            group = list(tied)
            for i, hit in enumerate(sorted(group, key=lambda h: h["id"]), group[0][rank]):
                hit[rank] = i
    for hit in hits:
        hit["score"] = _fusion(hit)
    return sorted(hits, key=lambda h: (-h["score"], h["id"]))


def verified_hybrid(reply: dict, pool: CandidatePool) -> list[dict]:
    if (reply.get("engine"), reply.get("minsync"), reply.get("digest")) != (LIBRARIAN, MINSYNC, pool.digest):
        raise ValueError("wrong hybrid index or engine")
    hits = reply.get("hits")
    if (not isinstance(hits, list) or len(hits) != len(pool.spans)
            or not all(isinstance(h, dict) and isinstance(h.get("id"), str) for h in hits)
            or {h["id"] for h in hits} != pool.spans.keys()):
        raise ValueError("incomplete index coverage")
    for channel in ("vector", "bm25"):
        rank, score = channel + "Rank", channel + "Score"
        channel_hits = [h for h in hits if rank in h or score in h or channel == "vector"]
        if not channel_hits:
            raise ValueError("no lexical ranking")
        if any(type(h.get(rank)) is not int or not _score(h.get(score)) for h in channel_hits):
            raise ValueError("invalid channel hit")
        channel_hits.sort(key=lambda h: h[rank])
        if any(hit[rank] != index for index, hit in enumerate(channel_hits, 1)):
            raise ValueError("missing or duplicate rank")
        if any(a[score] < b[score] for a, b in zip(channel_hits, channel_hits[1:])):
            raise ValueError("channel score contradicts rank")
    previous = float("inf")
    for hit in hits:
        if (hit.get("bm25Score", 0) < 0 or not _score(hit.get("score")) or hit["score"] > previous
                or not isclose(hit["score"], _fusion(hit), rel_tol=1e-6)):
            raise ValueError("inconsistent hybrid fusion")
        previous = hit["score"]
    return hits
