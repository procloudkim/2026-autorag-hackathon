"""Select evidence-backed two-hop paths from a fixed hybrid ranking."""

import re
from dataclasses import dataclass
from datetime import date, timedelta

MAX_CANDIDATES = 60
SEED_COUNT = 4
MAX_PATHS = 4
TOP_K = 10

PERIOD_FIELDS = {
    "ANNOUNCED_DEBT_GUARANTEE": "채무보증기간",
    "NAMED_GUARANTEE_CREDITOR": "채무보증기간",
    "ANNOUNCED_LOAN_DECISION": "대여기간",
    "NAMES_LOAN_BORROWER": "대여기간",
}


def connected(first: dict, second: dict) -> bool:
    if first["target_id"] != second["origin_id"]:
        return False
    if (first["kind"], second["kind"]) in {
        ("ANNOUNCED_DEBT_GUARANTEE", "NAMED_GUARANTEE_CREDITOR"),
        ("ANNOUNCED_LOAN_DECISION", "NAMES_LOAN_BORROWER"),
        ("HAS_MAJOR_SHAREHOLDER", "PLEDGES_SHARES"),
    }:
        return first["document_id"] == second["document_id"]
    return True


def pledge_contract(lender: str, borrower: str, loan: str, note: str, table: str) -> dict | None:
    """Corroborate the disclosed collateral on one row of the DART holdings report."""
    holder = re.escape(borrower)
    days = re.findall(r"거래일자 (\d{4}-\d{2}-\d{2})\b", loan)
    amounts = re.findall(
        rf"최대주주인 \(주\){holder}[이가] 보유한 당사의 보통주식 [\d,]+주\([^)]*\) 중 "
        r"([1-9]\d{0,2}(?:,\d{3})*)주\([^)]*\)를 담보로", note,
    )
    if len(days) != 1 or len(amounts) != 1:
        return None
    try:
        day = date.fromisoformat(days[0])
    except ValueError:
        return None
    rows = re.findall(
        rf"(?<!\S)(\d+) 주식회사 {holder} 본인 \S+ 의결권있는 주식 {amounts[0]} "
        rf"{re.escape(lender)} 주식회사 근질권설정 {re.escape(day.strftime('%Y.%m.%d'))}\b", table,
    )
    if len(rows) != 1:
        return None
    return {"shares": int(amounts[0].replace(",", "")), "date": days[0], "row": int(rows[0])}


def _exclusive_end(last: date) -> str:
    if last == date.max:
        raise ValueError("contract end exceeds the supported calendar")
    return (last + timedelta(days=1)).isoformat()


def contract_period(kind: str, text: str) -> tuple[str | None, str | None]:
    """The filing gives an inclusive last day, the comparison uses [start, end)."""
    field = PERIOD_FIELDS.get(kind)
    if not field or field not in text:
        return None, None
    period = re.search(field + r"\s+시작일 (\S+) 종료일 (\S+)", text)
    if not period or text.count(field) != 1:
        raise ValueError("unreadable contractual period")
    start = date.fromisoformat(period[1])
    if start.isoformat() == period[1] and period[2] == "없음":
        return start.isoformat(), None
    last = date.fromisoformat(period[2])
    if last < start or (start.isoformat(), last.isoformat()) != period.groups():
        raise ValueError("invalid contractual period")
    return start.isoformat(), _exclusive_end(last)


def contract_notice(kind: str, document: str, text: str, published: str) -> dict[str, str]:
    """Require the exact prior receipt and a single explicit contract field."""
    field = PERIOD_FIELDS.get(kind)
    if not field or not re.fullmatch(r"DART-\d{14}", document):
        return {}
    receipt = document.removeprefix("DART-")
    if re.fullmatch(rf"정정대상 공시서류 접수번호 {receipt} {field}을 이 공시로 대체(?:합니다|한다)\.?", text):
        return {"replaced_at": published}
    end = re.fullmatch(rf"관련공시 접수번호 {receipt} {field} 종료일 (\d{{4}}-\d{{2}}-\d{{2}})", text)
    if end:
        return {"valid_to": _exclusive_end(date.fromisoformat(end[1]))}
    return {}


@dataclass(frozen=True)
class Step:
    relation_id: str
    evidence_id: str
    published_at: str
    valid_from: str | None = None
    valid_to: str | None = None
    replaced_at: str | None = None

    def exclusion(self, cutoff: str) -> str | None:
        if self.replaced_at and self.replaced_at <= cutoff:
            return "replaced"
        if self.valid_from and cutoff < self.valid_from:
            return "not_started"
        if self.valid_to and cutoff >= self.valid_to:
            return "expired"
        return None


RiskPath = tuple[Step, Step]


def expand(ranked: list[str], paths: list[RiskPath], cutoff: str, *, temporal: bool) -> dict:
    position = {key: i for i, key in enumerate(ranked)}
    eligible = [path for path in paths if all(
        step.published_at <= cutoff and step.evidence_id in position for step in path
    ) and any(step.evidence_id in ranked[:SEED_COUNT] for step in path)]

    def priority(path: RiskPath):
        return sorted(position[step.evidence_id] for step in path), [step.relation_id for step in path]

    selected, promoted, excluded = [], [], []
    for path in sorted(eligible, key=priority):
        ids = [step.relation_id for step in path]
        reason = (path[0].exclusion(cutoff) or path[1].exclusion(cutoff)) if temporal else None
        if reason or len(selected) == MAX_PATHS:
            excluded.append({"relations": ids, "reason": reason or "path_budget"})
            continue
        selected.append(ids)
        promoted.extend(step.evidence_id for step in path)
    return {"ranked": list(dict.fromkeys(promoted + ranked))[:TOP_K], "selected": selected, "excluded": excluded}
