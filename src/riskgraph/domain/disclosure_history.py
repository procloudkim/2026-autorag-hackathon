"""공시 이력: one company's 행동 공시 and 주의 사건 in date order, as the public lookup shows them (ADR 4003)."""

from collections.abc import Iterable, Mapping
import re

from riskgraph.domain.watch_events import ALLOTMENT_RULES, BEHAVIOUR_RULES_V2, REFILED, behaviour_filing, watch_event

# kind -> (what the page calls it, the lane of the timeline it is drawn in)
KINDS = {
    "controlling_shareholder_change": ("최대주주 변경", "지배권"),
    "share_transfer_contract": ("최대주주 변경을 수반하는 주식양수도 계약", "지배권"),
    "controlling_stake_pledged": ("최대주주 변경을 수반하는 주식 담보 제공", "지배권"),
    "control_dispute": ("경영권 분쟁 소송", "지배권"),
    "convertible_bond_issue": ("전환사채 발행 결정", "자금 조달"),
    "rights_issue": ("유상증자 결정", "자금 조달"),
    "capital_reduction": ("감자 결정", "자금 조달"),
    "debt_guarantee": ("타인에 대한 채무보증", "타인 지원"),
    "lending": ("금전대여 결정", "타인 지원"),
    "collateral_for_others": ("타인에 대한 담보 제공", "타인 지원"),
    "debt_assumption": ("채무 인수", "타인 지원"),
    "business_suspension": ("영업정지", "영업"),
    "customer_loss": ("거래처와의 거래 중단", "영업"),
    "embezzlement": ("횡령 및 배임", "주의 사건"),
    "unfaithful_disclosure": ("불성실공시법인 지정", "주의 사건"),
    "rehabilitation": ("회생절차, 파산, 부도", "주의 사건"),
    "delisting_decision": ("상장폐지 결정", "주의 사건"),
    "delisting_cause": ("상장폐지 사유 발생", "주의 사건"),
    "managed_issue": ("관리종목 지정", "주의 사건"),
    "rumour_halt": ("풍문 또는 보도로 인한 매매거래정지", "주의 사건"),
    "investor_protection_halt": ("투자자 보호를 위한 매매거래정지", "주의 사건"),
    "accounting_violation": ("회계처리 기준 위반", "주의 사건"),
    "report_not_filed": ("사업보고서 미제출", "주의 사건"),
}


def history_kind(title: str) -> str | None:
    """Where a title belongs in a 공시 이력, if anywhere: a 행동 공시 by the second title rules, a rights issue or a 주의 사건."""
    if REFILED.search(title):
        return None
    if behaviour_filing(title, rules=ALLOTMENT_RULES):
        return "rights_issue"  # the allotment method is not in the title, so it is not told apart here
    return behaviour_filing(title, rules=BEHAVIOUR_RULES_V2) or watch_event(title)


def size_text(measure: str, value: float) -> str:
    """A stored size as the form words it: the item's name, the number, and the unit the name carries in brackets."""
    name, unit = re.fullmatch(r"(.*?)(?:\((%|원)\))?", measure).groups()
    return f"{name} {value:,.2f}".rstrip("0").rstrip(".") + (unit or "")


def disclosure_histories(rows: Iterable[Mapping], sizes: Mapping[str, str]) -> dict:
    """Every company of the title lists with its 공시 이력; `sizes` holds a size text per receipt number where the body was read."""
    companies: dict[str, dict] = {}
    days = []
    for row in sorted(rows, key=lambda row: (row["published_at"], row["receipt_no"])):
        days.append(row["published_at"])
        company = companies.setdefault(row["dart_corp_code"], {"events": []})
        company.update(name=row["company"], stock_code=row["stock_code"], market=row["market"])  # the latest filing names it
        kind = history_kind(row["title"])
        if kind:
            company["events"].append([row["published_at"], kind, row["title"], row["receipt_no"], sizes.get(row["receipt_no"], "")])
    listed = sorted(companies.values(), key=lambda company: (company["name"], company["stock_code"]))
    return {"period": [days[0], days[-1]] if days else [],
            "companies": [{key: company[key] for key in ("name", "stock_code", "market", "events")} for company in listed]}
