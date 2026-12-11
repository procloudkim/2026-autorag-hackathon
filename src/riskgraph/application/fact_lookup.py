"""Answer a number question from stored facts as of a day; an empty answer means no public value yet."""

from collections.abc import Callable

from riskgraph.domain.fact_route import route
from riskgraph.domain.filing import is_state_form

Rows = Callable[..., list[dict]]  # a port: keyword arguments in, fact or catalog rows out


def as_of(standing_facts: Rows, company: str, item: str, day: str,
          form: str | None = None, row_key: str | None = None, column: str | None = None) -> list[dict]:
    """Every value standing on that day, newest filing first.

    A 건별 서식 may give several, one per filing. A 상태 서식 restates everything, so only its newest report answers."""
    found = standing_facts(company=company, item=item, day=day, form=form, row_key=row_key, column=column)
    if found and is_state_form(found[0]["base_form"]):
        found = [fact for fact in found if fact["document_id"] == found[0]["document_id"]]
    return found


SHORTLIST = 30  # how many candidates a chooser is shown; wording alone often leaves the right item below third place


def answer(catalog: Rows, standing_facts: Rows, company: str, question: str, day: str,
           choose: Callable[[str, list[dict]], int | None] | None = None) -> list[tuple[dict, list[dict]]]:
    """The closest items with their values, best first; empty means the question is left unanswered.

    With a chooser, a wider shortlist is offered and only the one item it picks is answered. The chooser returns
    a position in the shortlist or None; it never supplies a value: values always come from the store."""
    entries = catalog(company=company, day=day)
    if choose is None:
        picked = route(question, entries)
    else:
        shortlist = route(question, entries, top=SHORTLIST)
        position = choose(question, shortlist) if shortlist else None
        picked = [shortlist[position]] if position is not None and 0 <= position < len(shortlist) else []
    return [(entry, as_of(standing_facts, company, entry["item_path"], day, entry["base_form"], entry["row_key"], entry["column_name"]))
            for entry in picked]
