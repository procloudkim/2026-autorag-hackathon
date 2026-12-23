"""Keep a filing's written value separate from the claims its other cells corroborate."""

import re
from decimal import Decimal

from riskgraph.domain.table_facts import EMPTY, TOTAL, check_total, correction_matches


def _compact(text: str | None) -> str:
    return "".join((text or "").split())


def _body_label(cell: dict) -> str:
    return "" if cell.get("row_key") is not None else _compact(cell.get("item_path", "").split(" > ")[-1])


def _targets(statement: dict, cell: dict) -> bool:
    key = _compact(statement.get("row_key"))
    return bool(key) and cell.get("row_key") is None and key in (_body_label(cell), _compact(cell.get("item_path")))


def _agreement(stated: str, body: str) -> tuple[bool, Decimal | None]:
    """A shorthand rate confirms just that rate, only when its basis is unambiguous."""
    text, terms = _compact(stated), _compact(body)
    percent = r"(\d+(?:\.\d+)?)%"
    if rate := re.fullmatch(r"만기보장수익[율률][:：]?" + percent, text):
        candidates = re.findall(r"전자등록금액의" + percent + "에해당하는금액을일시상환", terms) if "만기" in terms else []
    elif rate := re.fullmatch(r"(?:[^%]*조기상환청구권[^%]*-)?조기상환수익[율률]연" + percent, text):
        candidates = re.findall("조기상환수익[율률]연" + percent, terms)
    else:
        return correction_matches(stated, body), None
    value = Decimal(rate[1])
    return (True, value) if list(map(Decimal, candidates)) == [value] else (False, None)


def _compare(statement: dict, cells: list[dict]) -> dict:
    stage = _compact(statement["column_name"])
    matches = [cell for cell in cells if _targets(statement, cell)]
    body = matches[0] if len(matches) == 1 else None
    reason = rate = None
    note = statement.get("note")
    value = _compact(statement["value_text"])
    if statement.get("source_missing") or (body and body.get("source_missing")):
        reason = "원문에서 대조할 값을 확인할 수 없습니다."
    elif value in EMPTY:
        reason = f"{stage}의 빈칸으로 해당 값을 확인할 수 없습니다."
    elif value.startswith("<정정") and value.endswith("참조") and (not note or not value.startswith("<" + stage)):
        reason = f"{stage} 칸이 참조하는 주석을 확인할 수 없습니다."
    elif body is None:
        reason = f"{stage} 칸과 대조할 본문 항목을 특정할 수 없습니다."
    else:
        stated = note["text"] if note else statement["value_text"]
        agrees, rate = _agreement(stated, body["value_text"])
        if not agrees:
            source = "주석" if note else "표기"
            claim = "적용 환율과 환산액" if "환율" in stated else "해당 값"
            reason = f"{stage} {source} 및 본문 대조 결과 {claim}을 확정할 수 없습니다."
    return {"stage": stage, "statement": statement, "body": body, "rate_percent": rate,
            "decision": "abstain" if reason else "supported", "reason": reason}


def qualify(row: dict) -> dict:
    fact = row.copy()
    current, previous = fact.pop("current_cells", []), fact.pop("previous_cells", [])
    if reason := fact.pop("scope_note", None):
        return dict(fact, decision="abstain", check_note=reason, comparisons=[])
    label = _body_label(fact)
    bodies = {"정정전": previous, "정정후": current}
    stage = _compact(fact.get("column_name"))
    if stage in bodies:
        check = _compare(fact, bodies[stage])
        return dict(fact, decision=check["decision"], check_note=check["reason"], comparisons=[check])
    comparisons = [_compare(cell, cells) for name, cells in bodies.items() if label
                   for cell in current if _compact(cell["column_name"]) == name and _targets(cell, fact)]
    note = next((c["reason"] for c in comparisons if c["stage"] == "정정후" and c["reason"]), None)
    if fact.get("source_missing"):
        note = "원문에서 기재값을 확인할 수 없습니다."
    elif _compact(fact["value_text"]) in EMPTY:
        note = "빈칸으로 해당 값을 확인할 수 없습니다."
    decision = "abstain" if note else "supported"
    if (total := TOTAL.match(label)) and fact.get("value_number") is not None:
        group = fact["item_path"].rpartition(" > ")[0]
        parts = [c for c in current if c["table_no"] == fact["table_no"] and c["row_key"] is not None
                 and c["item_path"] == group and _compact(c["column_name"]) == total[1] and not c.get("source_missing")]
        calculated, difference = check_total(fact["item_path"], fact["row_no"], fact["value_number"],
                                            [(p["row_no"], p["value_number"]) for p in parts])
        if calculated is not None:
            fact.update(parts=parts, sum=calculated)
        if difference and not note:
            decision, note = "qualified", difference
    return dict(fact, decision=decision, check_note=note, comparisons=comparisons)
