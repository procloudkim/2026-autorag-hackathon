"""Answer a number question from stored facts as of a day; an empty answer means no public value yet."""

from collections.abc import Callable

from riskgraph.domain.fact_route import route

# These forms restate the whole position each time, so only the newest report counts.
STATE_FORMS = ("주식등의대량보유상황보고서",)


def as_of(live_facts: Callable[..., list[dict]], company: str, item: str, day: str,
          form: str | None = None, row_key: str | None = None, column: str | None = None) -> list[dict]:
    """Every value still standing on that day; event forms may give several, one per filing."""
    found = live_facts(company=company, item=item, day=day, form=form, row_key=row_key, column=column)
    if found and found[0]["form"].startswith(STATE_FORMS):
        found = [fact for fact in found if fact["document_id"] == found[0]["document_id"]]
    return found


def answer(catalog: Callable[..., list[dict]], live_facts: Callable[..., list[dict]],
           company: str, question: str, day: str) -> list[tuple[dict, list[dict]]]:
    """The closest items with their values, best first; empty means the question is left unanswered."""
    return [(entry, as_of(live_facts, company, entry["item_path"], day, entry["base_form"], entry["row_key"], entry["column_name"]))
            for entry in route(question, catalog(company=company, day=day))]
