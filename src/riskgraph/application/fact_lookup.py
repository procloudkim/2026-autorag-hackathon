"""Answer a number question from stored facts as of a day; an empty answer means no public value yet."""

import re
from collections.abc import Callable, Container

from riskgraph.domain.fact_checks import qualify
from riskgraph.domain.fact_route import (
    ALL_OF_IT, PLEDGE, SHARE_TOTAL, Near, asks_pledged_total, names_only_the_whole_pledge, route,
)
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
           choose: Callable[[str, list[dict]], int | None] | None = None, top: int = 3,
           near: Near | None = None) -> list[tuple[dict, list[dict]]]:
    """The closest items with their values, best first; empty means the question is left unanswered.

    With a chooser, a wider shortlist is offered and only the one item it picks is answered. The chooser returns
    a position in the shortlist or None; it never supplies a value: values always come from the store."""
    entries = catalog(company=company, day=day)
    # Every entry is the company's own, so its name in the question would only favour rows that happen to carry it.
    asked = COMPANY_MARK.sub(" ", question).replace(COMPANY_MARK.sub("", company).strip(), " ")
    if choose is None:
        picked = route(asked, entries, top=top, near=near)
    else:
        shortlist = route(asked, entries, top=SHORTLIST)
        position = choose(question, shortlist) if shortlist else None
        picked = [shortlist[position]] if position is not None and 0 <= position < len(shortlist) else []
    answers = []
    for entry in picked:
        rows = as_of(standing_facts, company, entry["item_path"], day, entry["base_form"], entry["row_key"], entry["column_name"])
        # None is a wildcard in as_of, but an exact position in the catalog.
        answers.append((entry, [r for r in rows if r.get("row_key") == entry["row_key"] and r.get("column_name") == entry["column_name"]]))
    return answers


COMPANY_MARK = re.compile(r"주식회사|\(주\)|㈜")
COLLECTED_UNTIL = "2023-08-31"  # shortcut: later holder reports exist but were not collected; raise it when they are


def pledged_total(catalog: Rows, standing_facts: Rows, company: str, question: str, day: str,
                  citable: Container[str] | None = None, largest_holders: Container[tuple[str, str]] = ()) -> dict | None:
    """The written total of the pledge contracts standing on the day, with its source and the sum of its rows.

    None when the question asks for something else or, without a word such as "모두", for a part. "not_stored" when no
    total was published by the day. "undecided" unless exactly one report states a readable total, every contract in
    its table is the kind of pledge asked for, the product can cite the filing and the question sets no further
    condition. "not_collected" when only the day is too late. Without `citable` every stored filing may be cited.
    `largest_holders` pairs a filing with the reporter it
    calls the largest shareholder; only then does "최대주주" name the holder."""
    if not asks_pledged_total(question):
        return None
    whole = ALL_OF_IT.search(question)
    undecided = {"status": "undecided"} if whole else None
    items = {(entry["base_form"], entry["item_path"]) for entry in catalog(company=company, day=day)
             if entry["row_key"] is None and SHARE_TOTAL.search(entry["item_path"] or "")}
    totals = [fact for form, item in items for fact in as_of(standing_facts, company, item, day, form)]
    if not totals:
        return {"status": "not_stored"} if whole else None
    if len(totals) != 1:
        return undecided
    total, = totals
    if total["decision"] == "abstain" or total["value_number"] is None:
        return undecided
    if not total["reporter"] or citable is not None and total["document_id"] not in citable:
        return undecided
    group = total["item_path"].rpartition(" > ")[0]
    contracts = [fact["value_text"] for fact in as_of(standing_facts, company, group, day, total["base_form"], column="계약의 종류")
                 if (fact["document_id"], fact["table_no"]) == (total["document_id"], total["table_no"])]
    asked_kind = re.compile("질권") if "질권" in question else PLEDGE
    if not contracts or not all(map(asked_kind.search, contracts)):
        return undecided
    holder = COMPANY_MARK.sub("", total["reporter"]).strip()
    holders = [holder, "최대주주"] if (total["document_id"], holder) in largest_holders else [holder]
    if not names_only_the_whole_pledge(COMPANY_MARK.sub("", question), company, *holders):
        return undecided
    if day > COLLECTED_UNTIL:
        return {"status": "not_collected", "until": COLLECTED_UNTIL}
    return {
        "status": "answered", "value": total["value_text"], "contracts": len(contracts), "decision": total["decision"],
        "row_sum": f"{total['sum']:,.0f}" if "sum" in total else None, "holder": total["reporter"],
        "document_id": total["document_id"], "title": total["form"], "published_at": str(total["published_at"]),
        "source_url": total["source_url"],
    }


SHOWN, FILINGS = 5, 5  # items on the number screen, and filings per item. Of 119 everyday questions 77 have the right item among five


def lookup(catalog: Rows, standing_facts: Rows, company: str, question: str, day: str, near: Near | None = None,
           largest_holders: Container[tuple[str, str]] = ()) -> dict:
    """What the number screen shows: the closest items, each with the filings that state it, newest first.

    The total of a pledge keeps its own rule, because single contracts of its table would pass for the total."""
    total = pledged_total(catalog, standing_facts, company, question, day, largest_holders=largest_holders)
    if total:
        return {"pledged_total": total, "items": [], "by_meaning": False}
    compared = []

    def noted(asked: str, names: list[str]):
        compared.append(near(asked, names) if near else None)
        return compared[-1]

    def plain(name: str | None) -> str | None:
        return name and " ".join(name.replace("&cr", " ").split())  # DART's mark for a new line

    items = []
    for entry, rows in answer(catalog, standing_facts, company, question, day, top=SHOWN, near=noted):
        values = list({(row["document_id"], row["value_text"]): {
            "value": plain(row["value_text"]), "company": row["company"], "published_at": str(row["published_at"]), "title": row["form"],
            "source_url": row["source_url"], "held": row["decision"] == "abstain", "note": row["check_note"],
            "named_by_model": row.get("origin") == "proposal"} for row in rows}.values())
        items.append({"form": entry["base_form"], "item": plain(entry["item_path"]), "row": plain(entry["row_key"]),
                      "column": plain(entry["column_name"]), "count": len(values), "values": values[:FILINGS]})
    return {"pledged_total": None, "items": items, "by_meaning": any(found is not None for found in compared)}
