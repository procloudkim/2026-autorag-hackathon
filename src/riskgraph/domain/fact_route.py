"""Connect a question to stored items by wording only; the model never picks or writes a number."""

from collections import Counter
from collections.abc import Sequence

from riskgraph.domain.retrieval_eval import bigrams, bm25


def label(entry: dict) -> str:
    return " ".join(str(entry[name]) for name in ("base_form", "item_path", "row_key", "column_name") if entry[name])


def route(question: str, entries: Sequence[dict], top: int = 3) -> list[dict]:
    """The catalog entries closest to the question, best first; empty when nothing is shared."""
    counts = {str(number): Counter(bigrams(label(entry))) for number, entry in enumerate(entries)}
    return [entries[int(number)] for number in bm25(bigrams(question), counts, counts)[:top]]
