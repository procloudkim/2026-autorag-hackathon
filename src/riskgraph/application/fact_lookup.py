"""Answer a number question from stored facts as of a day; an empty answer means no public value yet."""

from collections.abc import Callable

# These forms restate the whole position each time, so only the newest report counts.
STATE_FORMS = ("주식등의대량보유상황보고서",)


def as_of(live_facts: Callable[[str, str, str], list[dict]], company: str, item: str, day: str) -> list[dict]:
    """Every value still standing on that day; event forms may give several, one per filing."""
    found = live_facts(company, item, day)
    if found and found[0]["form"].startswith(STATE_FORMS):
        found = [fact for fact in found if fact["document_id"] == found[0]["document_id"]]
    return found
