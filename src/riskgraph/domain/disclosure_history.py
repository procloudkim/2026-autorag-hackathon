"""공시 이력: one company's 행동 공시 and 주의 사건 in date order, as the public lookup shows them (ADR 4003)."""

from collections.abc import Iterable, Mapping
import re

from riskgraph.domain.watch_events import ALLOTMENT_RULES, BEHAVIOUR_RULES_V2, REFILED, behaviour_filing, watch_event

WATCH_LANE = "주의 사건"
LATER_NOTICE = re.compile(r"진행사항|개선기간|이의신청|속개")
HALTS = frozenset({"rumour_halt", "investor_protection_halt"})  # for these a changed period continues a halt already announced
# kind -> (the term as the page names it, the lane of the timeline it is drawn in, the term in plain words for a first-time reader)
KINDS = {
    "controlling_shareholder_change": ("최대주주 변경", "지배권", "기업의 주식을 가장 많이 가진 주주가 바뀌었다는 공시입니다."),
    "share_transfer_contract": ("최대주주 변경을 수반하는 주식양수도 계약", "지배권",
                                "최대주주가 자기 주식을 넘기는 계약을 맺었다는 공시입니다. 계약대로 되면 최대주주가 바뀝니다."),
    "controlling_stake_pledged": ("최대주주 변경을 수반하는 주식 담보 제공", "지배권",
                                  "최대주주가 자기 주식을 담보로 맡긴 계약입니다. 빚을 갚지 못해 담보가 넘어가면 최대주주가 바뀔 수 있어요."),
    "control_dispute": ("경영권 분쟁 소송", "지배권", "기업의 경영권을 두고 주주나 이사 사이에 소송이나 신청이 제기됐다는 공시입니다."),
    "convertible_bond_issue": ("전환사채 발행 결정", "자금 조달",
                               "나중에 주식으로 바꿀 수 있는 채권(전환사채)을 발행해 돈을 빌리기로 한 결정입니다. 주식으로 바뀌면 기존 주주의 지분 비율이 줄어요."),
    "rights_issue": ("유상증자 결정", "자금 조달",
                     "새 주식을 발행해 돈을 받고 파는 결정입니다. 특정한 상대에게 파는지(제3자배정), 기존 주주에게 파는지(주주배정), 누구에게나 파는지(일반공모)는 제목에 없어서 이 조회 화면에서는 구분하지 않습니다."),
    "capital_reduction": ("감자 결정", "자금 조달", "기업의 자본금을 줄이는 결정입니다. 주식을 합치거나 없애 주식 수를 줄이는 방식과 한 주의 액면 금액(주식에 적힌 기준 금액)을 낮추는 방식이 있어요."),
    "debt_guarantee": ("타인에 대한 채무보증", "타인 지원",
                       "다른 기업이나 개인이 빚을 갚지 못하면 대신 갚겠다고 보증한 결정입니다. 계열사 보증처럼 흔한 경우도 많습니다."),
    "lending": ("금전대여 결정", "타인 지원", "기업의 돈을 다른 기업이나 개인에게 빌려주기로 한 결정입니다."),
    "collateral_for_others": ("타인에 대한 담보 제공", "타인 지원", "다른 기업이나 개인의 빚을 위해 기업의 재산을 담보로 내놓은 결정입니다."),
    "debt_assumption": ("채무 인수", "타인 지원", "다른 기업이나 개인의 빚을 대신 떠안기로 한 결정입니다."),
    "business_suspension": ("영업정지", "영업", "영업의 전부나 주요 부분이 멈췄다는 공시입니다."),
    "customer_loss": ("거래처와의 거래 중단", "영업", "주요 거래처와의 거래가 끊겼다는 공시입니다."),
    "embezzlement_suspected": ("횡령 및 배임 혐의", WATCH_LANE,
                               "임직원이 기업의 돈을 빼돌렸거나(횡령) 기업에 손해를 끼쳤다는(배임) 혐의를 기업이 직접 확인했거나 검찰이 재판에 넘긴 때, 또는 그 뒤의 진행 상황을 알린 공시입니다. 혐의 단계이며 확정된 사실이 아닙니다. 자회사에서 생긴 일도 포함됩니다."),
    "embezzlement_confirmed": ("횡령 및 배임 사실 확인", WATCH_LANE,
                               "횡령이나 배임 혐의가 사실로 확인됐다고 알린 공시입니다. 보통 법원의 최종 판결이 나온 뒤에 냅니다. 자회사에서 생긴 일도 포함됩니다."),
    "unfaithful_disclosure": ("불성실공시법인 지정", WATCH_LANE,
                              "공시를 제때 하지 않거나 거짓으로 해서(공시불이행), 이미 한 공시를 뒤집어서(공시번복), 중요한 내용을 크게 바꿔서(공시변경) 거래소가 지정한 것입니다."),
    "rehabilitation": ("회생절차, 파산, 부도", WATCH_LANE, "법원에 회생절차(빚을 조정해 기업을 살리는 절차)나 파산이 신청됐거나, 법원이 회생절차를 시작하기로 결정했거나, 부도(어음이나 수표를 제때 갚지 못한 것)가 났다는 공시입니다."),
    "delisting_decision": ("상장폐지 결정", WATCH_LANE, "거래소가 그 기업 주식의 상장을 폐지하기로 결정한 것입니다."),
    "delisting_cause": ("상장폐지 사유 발생", WATCH_LANE,
                        "상장폐지 기준에 해당하는 사유가 생겼거나, 상장을 유지해도 되는지 따지는 심사(상장적격성 실질심사)의 사유가 생겼거나 그 대상으로 결정된 것입니다."),
    "managed_issue": ("관리종목 지정", WATCH_LANE, "상장폐지 우려가 있어 거래소가 투자자에게 주의를 주려고 지정한 것입니다."),
    "rumour_halt": ("풍문 또는 보도로 인한 매매거래정지", WATCH_LANE, "중요한 소문이나 보도가 사실인지 확인될 때까지 거래소가 주식 거래를 멈춘 것입니다."),
    "investor_protection_halt": ("투자자 보호를 위한 매매거래정지", WATCH_LANE, "투자자 보호가 필요하다고 보아 거래소가 주식 거래를 멈춘 것입니다."),
    "accounting_violation": ("회계처리 기준 위반", WATCH_LANE, "회계 기준을 어긴 일로 증권선물위원회(금융당국의 회계 감독 기구)가 검찰에 고발하거나 통보했거나, 임원 해임을 권고했거나, 검찰이 재판에 넘겼다는 공시입니다."),
    "report_not_filed": ("사업보고서 미제출", WATCH_LANE, "정해진 기한까지 사업보고서를 내지 않은 것입니다."),
}


def history_kind(title: str) -> str | None:
    """Where a title belongs in a 공시 이력, if anywhere: a 행동 공시 by the second title rules, a rights issue or a 주의 사건."""
    if REFILED.search(title):
        return None
    if behaviour_filing(title, rules=ALLOTMENT_RULES):
        return "rights_issue"  # the allotment method is not in the title, so it is not told apart here
    kind = behaviour_filing(title, rules=BEHAVIOUR_RULES_V2) or watch_event(title)
    if kind == "embezzlement":  # the page keeps an allegation apart from a confirmed fact (ADR 4003.07)
        return "embezzlement_confirmed" if "사실확인" in "".join(title.split()) else "embezzlement_suspected"
    return kind


def follows_up(kind: str, title: str) -> bool:
    """Whether a 주의 사건 title is a later notice about a matter already announced, not a new one."""
    flat = "".join(title.split())
    return KINDS[kind][1] == WATCH_LANE and bool(LATER_NOTICE.search(flat) or (kind in HALTS and "기간변경" in flat))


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
            company["events"].append([row["published_at"], kind, row["title"], row["receipt_no"], sizes.get(row["receipt_no"], ""),
                                      int(follows_up(kind, row["title"]))])
    listed = sorted(companies.values(), key=lambda company: (company["name"], company["stock_code"]))
    return {"period": [days[0], days[-1]] if days else [],
            "companies": [{key: company[key] for key in ("name", "stock_code", "market", "events")} for company in listed]}
