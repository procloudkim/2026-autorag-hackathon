"""Answer a number question from stored facts as of a day; an empty answer means no public value yet."""

from collections.abc import Callable

from riskgraph.domain.fact_checks import qualify
from riskgraph.domain.fact_route import route
from riskgraph.domain.filing import latest_reports

Rows = Callable[..., list[dict]]  # a port: keyword arguments in, fact or catalog rows out


def as_of(standing_facts: Rows, company: str, item: str, day: str,
          form: str | None = None, row_key: str | None = None, column: str | None = None) -> list[dict]:
    """Return the original cells with a decision, check note and separate prior/current comparisons.

    Events stay separate. Only the newest state report per issuer, form and reporter can answer.
    An abstention retains the reported text for audit, but cannot support a conclusion or a calculation."""
    found = standing_facts(company=company, item=item, day=day, form=form, row_key=row_key, column=column)
    return [qualify(fact) for fact in latest_reports(found)]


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
    answers = []
    for entry in picked:
        rows = as_of(standing_facts, company, entry["item_path"], day, entry["base_form"], entry["row_key"], entry["column_name"])
        # None is a wildcard in as_of, but an exact position in the catalog.
        answers.append((entry, [r for r in rows if r.get("row_key") == entry["row_key"] and r.get("column_name") == entry["column_name"]]))
    return answers
