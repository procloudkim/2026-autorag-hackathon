"""Connect a question to stored items by wording only; the model never picks or writes a number."""

import re
from collections import Counter
from collections.abc import Callable, Sequence

from riskgraph.domain.filing_words import filing_words
from riskgraph.domain.retrieval_eval import bigrams, bm25, bm25_scores

Near = Callable[[str, list[str]], Sequence[float] | None]  # a port: how close each name is in meaning, None when unknown


def label(entry: dict) -> str:
    return " ".join(str(entry[name]) for name in ("base_form", "item_path", "row_key", "column_name") if entry[name])


DAY_ASKED, NUMBER_ASKED = re.compile("언제|날짜|며칠|일자"), re.compile("얼마|몇")


def route(question: str, entries: Sequence[dict], top: int = 3, near: Near | None = None) -> list[dict]:
    """The catalog entries closest to the question, best first; by letters alone empty when nothing is shared.

    "언제" asks for a day and "얼마" for a number: when some items have such a value, only they can answer.
    With `near` the letters and the meaning weigh the same, and the letters may also match the names that filings
    give to the everyday words of the question. By letters alone those names cost more exact hits than they won."""
    asked = "has_day" if DAY_ASKED.search(question) else "has_number" if NUMBER_ASKED.search(question) else None
    if asked:
        entries = [entry for entry in entries if entry.get(asked)] or entries
    names = [label(entry) for entry in entries]
    counts = {str(number): Counter(bigrams(name)) for number, name in enumerate(names)}
    meant = near(question, names) if near and names else None
    if meant is None:
        return [entries[int(number)] for number in bm25(bigrams(question), counts, counts)[:top]]
    written = bm25_scores(bigrams(" ".join([question, *filing_words(question)])), counts, counts)
    most, low, spread = max(written.values(), default=1), min(meant), max(meant) - min(meant) or 1
    scores = [written.get(str(number), 0) / most + (value - low) / spread for number, value in enumerate(meant)]
    return [entries[number] for number in sorted(range(len(entries)), key=lambda number: -scores[number])[:top]]


SHARE_TOTAL = re.compile(r"(?:^| > )합계\s*\([^)]*주식[^)]*수\s*\)$")
PLEDGE = re.compile("담보|질권")
SHARE_COUNT = re.compile(r"몇\s*주|주식(?:의)?\s*(?:수|총수|총합|합계)")
ALL_OF_IT = re.compile("모두|합계|전체|전부|총")
# Every word a question about the whole pledge may use. A lender, a date, "새로" or "%" is not here: it asks for something else.
WHOLE_PLEDGE_WORDS = re.compile(
    "(?:주식|담보계약|담보|근?질권|총|수|합계|총합)+(?:은|는|이|가|을|를|의|로|에)?|모두|전체|전부|중|가운데|"
    "맡긴|맡겨진|잡힌|제공한|제공된|제공|설정한|설정된|몇주(?:인가요?|입니까|일까요?|예요|이에요|야|죠)?")


def asks_pledged_total(question: str) -> bool:
    """A pledge and a number of shares must both be named: issued or held shares are other numbers."""
    return bool(PLEDGE.search(question) and SHARE_COUNT.search(question))


def names_only_the_whole_pledge(question: str, issuer: str, *holders: str) -> bool:
    """A holder pledges, the issuer's shares are pledged, and nothing else in the question narrows the total.

    The issuer counts only right before the shares: "가나 담보로 맡긴 주식" may mean the shares 가나 pledged."""
    rest = re.sub(rf"({'|'.join(map(re.escape, holders))})(이|가|인)\s", " ", re.sub(r"몇\s*주\s*", "몇주", question))
    rest = re.sub(rf"{re.escape(issuer)}의?\s+(?=(담보\s*)?주식)", " ", rest)
    words = rest.rstrip("?.! ").split()
    topics = sum(word.endswith(("은", "는")) for word in words)
    if topics > 1 or len(re.findall("주식(?!담보)", question)) > 1 + ("중" in words or "가운데" in words):
        return False  # it asks for a second number, unless one part is named "among" the shares
    return all(map(WHOLE_PLEDGE_WORDS.fullmatch, words))
