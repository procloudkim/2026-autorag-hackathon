"""Rules about a filing as a whole: its form, and which filings are versions of one another."""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping

from riskgraph.domain.table_facts import typed
from riskgraph.domain.watch_events import REFILED

BRACKETS = re.compile(r"\[[^\]]*\]")
# These forms restate the whole position each time, so only the newest report counts.
STATE_FORMS = ("주식등의대량보유상황보고서",)
FIRST_SUBMISSION_FORMS = ("주요사항보고서", "공개매수신고서", "공개매수설명서")
COVER_DATE = re.compile(r"귀\s*중")


def base_form(title: str) -> str:
    """The form without its correction marker, so a correction and its original share one name."""
    return BRACKETS.sub("", title).strip()


def is_correction(title: str) -> bool:
    return any("정정" in marker for marker in BRACKETS.findall(title))


def names_first_filing(title: str) -> bool:
    return is_correction(title) and base_form(title).startswith(FIRST_SUBMISSION_FORMS)


def declared_first_day(text: str, published_at: str | None = None) -> str:
    field = "정정대상공시서류의최초제출일"
    values = re.findall(r"\s*".join(field) + r"\s*[:：]?\s*(\d{4}\s*[-.년]\s*\d{1,2}\s*[-.월]\s*\d{1,2})(?!\d)", text)
    days = {typed(value, field)[1] for value in values}
    day = days.pop() if len(days) == 1 else None
    if not day or published_at and day > published_at:
        raise ValueError("missing or invalid first submission date")
    return day


def is_state_form(form: str) -> bool:
    return base_form(form).startswith(STATE_FORMS)


def latest_reports(rows: Iterable[dict]):
    """Rows arrive newest first, including a marker when a report omits the requested field."""
    latest, uncertain = {}, set()
    for row in rows:
        if is_state_form(row["base_form"]):
            issuer = row.get("corp_code") or row.get("company"), row["base_form"]
            reporter = row.get("reporter")
            if not reporter:
                uncertain.add(issuer)
            elif latest.setdefault((issuer, reporter), row["document_id"]) != row["document_id"]:
                continue
            if issuer in uncertain:
                row = dict(row, scope_note="보고자를 특정하지 못해 어느 보고가 최신인지 확정할 수 없습니다.")
        if row.get("item_path", "") is not None:
            yield row


def sources_by_receipt(titles: Iterable[Mapping]) -> dict[str, Mapping]:
    sources = {}
    for title in titles:
        receipt = title["receipt_no"]
        if receipt in sources:
            raise ValueError("duplicate DART source receipt")
        sources[receipt] = title
    return sources


def verified_corp_code(document: Mapping, source: Mapping) -> str:
    code = source["dart_corp_code"]
    if (not code or document.get("corp_code") and document["corp_code"] != code
            or str(document["published_at"]) != source["published_at"] or document["form"] != source["title"]):
        raise ValueError(f"DART source mismatch: {source['receipt_no']}")
    return code


def apply_version(document: dict, versions: Mapping) -> None:
    """Use the receipt identified by the filing's DART 본문선택 list, if captured."""
    receipt = document["document_id"].removeprefix("DART-")
    reference = versions.get(receipt)
    if reference is None:
        return
    code = verified_corp_code(document, reference)
    first, day = reference.get("first_receipt_no"), reference.get("first_published_at")
    if reference["receipt_no"] != receipt or not re.fullmatch("[0-9]{8}", code):
        raise ValueError("invalid DART selector")
    if first or day or is_correction(document["form"]):
        if (not re.fullmatch("[0-9]{14}", first or "") or first == receipt or not day
                or typed(day, "")[1] != day or day > str(document["published_at"])):
            raise ValueError("invalid DART first receipt or publication date")
        document.update(first_receipt_no=first, first_published_at=day)
    document["corp_code"] = code


def corrected_day(facts: Iterable, title: str, published_at: str) -> str | None:
    """The day of the filing a correction replaces, as the correction itself states it.

    Exchange forms can name a prior correction under 정정관련 공시서류제출일.
    The cover is a fallback for forms without a dedicated first-submission field."""
    facts = [fact for fact in facts if fact.day and fact.path]
    named = [fact.day for fact in facts if "".join(fact.path[-1].split()).endswith("정정관련공시서류제출일")]
    if named:
        return named[0]
    cover = [fact.day for fact in facts if COVER_DATE.search(fact.path[-1]) and fact.day < published_at]
    return cover[0] if is_correction(title) and cover else None


def _filing_key(document: Mapping, day) -> tuple:
    issuer = document.get("corp_code") or ("name", document["company"])
    return issuer, document["base_form"], str(day)


def _candidates(documents: list[Mapping], titles: Iterable[Mapping]):
    """Include all receipts on the referenced dates, even if only some bodies were loaded."""
    on_day = defaultdict(set)
    known, refiled, attachments = set(), set(), set()

    def register(key, receipt, title, corrected=False):
        on_day[key].add(receipt)
        known.add(receipt)
        if corrected or REFILED.search(title):
            refiled.add(receipt)
        if title.startswith("[첨부추가]"):
            attachments.add(receipt)

    wanted = set()
    referenced = set()
    for doc in documents:
        register(_filing_key(doc, doc["published_at"]), doc["document_id"], doc.get("form", ""), doc["corrects_day"])
        if doc["corrects_day"]:
            wanted.add(_filing_key(doc, doc["corrects_day"]))
        if doc.get("first_receipt_no"):
            referenced.add(doc["first_receipt_no"])
    for row in titles:
        key = row["dart_corp_code"], base_form(row["title"]), row["published_at"]
        if key in wanted or row["receipt_no"] in referenced:
            register(key, "DART-" + row["receipt_no"], row["title"])
    return on_day, known, refiled, attachments


def families(documents: Iterable[Mapping], titles: Iterable[Mapping] = ()) -> dict[str, tuple[str, str] | tuple[None, None]]:
    """Assign each filing once, in publication order. Later filings cannot merge earlier decisions.

    A major report or tender offer names its first filing. An exchange correction may name another
    correction. A title without its body can rule out a match but cannot prove one.
    A conflicting target has no family or decision date and remains a correction record only.
    """
    ordered = sorted(documents, key=lambda d: (str(d["published_at"]), bool(d["corrects_day"]), d["document_id"]))
    on_day, known, refiled, attachments = _candidates(ordered, titles)
    result, unloaded, identified = {}, {}, {}
    for doc in ordered:
        receipt, day = doc["document_id"], str(doc["published_at"])
        if not doc["corrects_day"]:
            result[receipt] = receipt, day
            continue
        target = str(doc["corrects_day"])
        if target > day:
            raise ValueError("target after correction")
        declares_first = names_first_filing(doc.get("form", ""))
        if reference := doc.get("first_receipt_no"):
            original = "DART-" + reference
            key = _filing_key(doc, doc["first_published_at"])
            if (doc["first_published_at"] > day or original in refiled and original not in attachments
                    or original in known and original not in on_day[key]):
                raise ValueError("inconsistent first receipt")
            if original in attachments:
                result[receipt] = receipt, target
                continue
            if not declares_first and target < doc["first_published_at"]:
                result[receipt] = None, None
                continue
            family = original if original in result else identified.setdefault((key, original), receipt)
            result[receipt] = family, target if declares_first else doc["first_published_at"]
            continue
        key = _filing_key(doc, target)
        candidates = on_day[key] - {receipt}
        if declares_first:
            candidates -= refiled
        family = receipt, target
        if len(candidates) == 1:
            family = result.get(candidates.pop(), family)
        elif not candidates and not declares_first:
            # Preserve the exchange rule for repeated references to the same absent version.
            family = unloaded.setdefault(key, family)
        result[receipt] = family
    return result
