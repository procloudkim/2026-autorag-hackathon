"""Link standing behaviour cases to their DART filings for retrospective verification."""

import re

from riskgraph.domain.disclosure_history import follows_up, history_kind
from riskgraph.domain.filing import base_form, sources_by_receipt, verified_corp_code
from riskgraph.domain.filing import declared_first_day as declared_first_day
from riskgraph.domain.watch_events import REFILED, SUBSIDIARY


def case_receipt(document_id: str) -> str:
    if not re.fullmatch(r"DART-[0-9]{14}", document_id):
        raise ValueError("invalid DART case ID")
    return document_id.removeprefix("DART-")


def excluded_title(title: str) -> str:
    if REFILED.search(title):
        return "refiled"
    flat = "".join(title.split())
    if SUBSIDIARY.search(flat):
        return "subsidiary"
    if flat.startswith("전환가액") and "조정" in flat:
        return "refixing"
    return "other_title"


def publication(source: dict, history: dict) -> dict:
    receipt, day, title = source["receipt_no"], source["published_at"], source["title"]
    kind = history_kind(title)
    event = history.get(receipt)
    if event and (not kind or event[:4] != (source["stock_code"], day, kind, title)
                  or event[6] != follows_up(kind, title)):
        raise ValueError(f"DART history mismatch: {receipt}")
    if kind and not event:
        raise ValueError(f"missing DART history: {receipt}")
    return {"receipt_no": receipt, "published_at": day, "title": title, "history_kind": kind,
            "history_status": "matched" if event else excluded_title(title)}


def first_publication_day(case: dict) -> str:
    return case.get("first_published_at") or case.get("declared_first_day") or str(case["decided_on"])


def original_filing(case: dict, source: dict, first_filings: dict, history: dict) -> dict:
    if not REFILED.search(case["form"]) and case["decided_on"] == case["published_at"]:
        return {"original_status": "as_filed"}
    day = first_publication_day(case)
    if max(day, case.get("declared_first_day") or "") > source["published_at"]:
        raise ValueError("first submission date after correction")
    key = source["dart_corp_code"], day, base_form(case["form"])
    candidates = first_filings.get(key, [])
    if first_receipt := case.get("first_receipt_no"):
        candidates = [row for row in candidates if row["receipt_no"] == first_receipt]
    family = case["original_ids"] or []
    if len(candidates) > 1 or len(family) > 1:
        return {"original_status": "ambiguous"}
    if not candidates or candidates[0]["stock_code"] != source["stock_code"]:
        return {"original_status": "unverified"}
    candidate = candidates[0]
    if family == ["DART-" + candidate["receipt_no"]]:
        return {"original_status": "linked", "original": publication(candidate, history)}
    if case.get("declared_first_day") or first_receipt:
        return {"original_status": "title_only", "candidate_receipt": candidate["receipt_no"]}
    return {"original_status": "unverified"}


def link_case_filings(cases: list[dict], titles: list[dict], history: dict) -> list[dict]:
    sources = sources_by_receipt(titles)
    first_filings = {}
    decision_days = {first_publication_day(case) for case in cases}
    for row in titles:
        if row["published_at"] in decision_days and not REFILED.search(row["title"]):
            key = row["dart_corp_code"], row["published_at"], base_form(row["title"])
            first_filings.setdefault(key, []).append(row)
    linked = []
    for case in cases:
        receipt = case_receipt(case["document_id"])
        source = sources.get(receipt)
        if not source:
            raise ValueError(f"missing DART source: {receipt}")
        if not source["stock_code"]:
            raise ValueError(f"DART case mismatch: {receipt}")
        linked.append({
            "document_id": case["document_id"], "company": case["company"], "behavior": case["behavior"],
            "measure": case["measure"], "value": case["value"], "decided_on": str(case["decided_on"]),
            "corp_code": verified_corp_code(case, source), "corp_code_from_title": not case["corp_code"],
            "stock_code": source["stock_code"], "declared_first_day": case.get("declared_first_day"),
            "first_receipt_no": case.get("first_receipt_no"), "first_published_at": case.get("first_published_at"),
            "publication": publication(source, history), "original": None,
            **original_filing(case, source, first_filings, history),
        })
    return linked
