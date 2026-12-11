"""Rules about a filing as a whole: its form, and which filings are versions of one another."""

from collections.abc import Iterable, Mapping
import re

BRACKETS = re.compile(r"\[[^\]]*\]")
# These forms restate the whole position each time, so only the newest report counts.
STATE_FORMS = ("주식등의대량보유상황보고서",)
COVER_DATE = re.compile(r"귀\s*중")


def base_form(title: str) -> str:
    """The form without its correction marker, so a correction and its original share one name."""
    return BRACKETS.sub("", title).strip()


def is_correction(title: str) -> bool:
    return any("정정" in marker for marker in BRACKETS.findall(title))


def is_state_form(form: str) -> bool:
    return base_form(form).startswith(STATE_FORMS)


def corrected_day(facts: Iterable, title: str, published_at: str) -> str | None:
    """The day of the filing a correction replaces, as the correction itself states it.

    Exchange forms name it under 정정관련 공시서류제출일. DART reports restate the original, so the date on
    their cover is the original's day whenever it is earlier than the correction."""
    facts = [fact for fact in facts if fact.day and fact.path]
    named = [fact.day for fact in facts if "".join(fact.path[-1].split()).endswith("정정관련공시서류제출일")]
    if named:
        return named[0]
    cover = [fact.day for fact in facts if COVER_DATE.search(fact.path[-1]) and fact.day < published_at]
    return cover[0] if is_correction(title) and cover else None


def families(documents: Iterable[Mapping]) -> dict[str, tuple[str, str]]:
    """For each document id: its family and the day the family's first version was filed.

    A family is a filing with every correction of it. A correction names the day of the version it replaces,
    which may itself be a correction, so links are followed through to the first version.
    shortcut: when a company filed the same form twice on the named day, the correction joins both; link by
    receipt number if a form ever states it."""
    documents = list(documents)
    parent: dict = {}

    def root(node):
        parent.setdefault(node, node)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    on_day: dict = {}
    for document in documents:
        on_day.setdefault((document["company"], document["base_form"], str(document["published_at"])), []).append(document["document_id"])
    for document in documents:
        root(document["document_id"])
        if document["corrects_day"]:
            day = (document["company"], document["base_form"], str(document["corrects_day"]))
            for target in on_day.get(day) or [day]:  # an unloaded target still ties together what names it
                parent[root(document["document_id"])] = root(target)
    members: dict = {}
    for document in documents:
        members.setdefault(root(document["document_id"]), []).append(document)
    result = {}
    for group in members.values():
        family = min(document["document_id"] for document in group)
        first = min(str(day) for document in group for day in (document["published_at"], document["corrects_day"]) if day)
        result.update({document["document_id"]: (family, first) for document in group})
    return result
