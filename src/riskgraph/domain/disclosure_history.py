"""공시 이력: one company's 행동 공시 and 주의 사건 in date order, as the public lookup shows them (ADR 4003)."""

import re
from collections.abc import Iterable, Mapping, Sequence

from riskgraph.domain.filing_size import CLEARED
from riskgraph.domain.watch_events import (
    ALLOTMENT_RULES,
    BEHAVIOUR_RULES_V2,
    NOT_ITS_OWN_EVENT,
    REFILED,
    behaviour_filing,
    watch_event,
)

# What the fixed analysis calls 주의 사건 is shown as two lanes, the way the exchange and the regulator sort them (ADR 4003.09).
TOLD_BY_THE_COMPANY, TAKEN_BY_THE_EXCHANGE = "기업이 알린 문제", "거래소가 내린 조치"
WATCH_LANES = (TOLD_BY_THE_COMPANY, TAKEN_BY_THE_EXCHANGE)
LATER_NOTICE = re.compile(r"진행사항|개선기간|이의신청|속개|가처분|항고|무효확인")
HALTS = frozenset({"rumour_halt", "investor_protection_halt"})  # for these a changed period continues a halt already announced
# kind -> (the term as the page names it, the lane of the timeline it is drawn in, the term in plain words for a first-time reader)
KINDS = {
    "controlling_shareholder_change": ("최대주주 변경", "지배권",
                                       "최대주주는 기업의 주식을 가장 많이 가진 주주입니다. 최대주주가 바뀌면 기업이 이 공시를 냅니다. "
                                       "가족이나 계열사가 가진 주식까지 더해 지분율을 적은 공시도 있습니다."),
    "share_transfer_contract": ("최대주주 변경을 수반하는 주식양수도 계약", "지배권",
                                "최대주주가 자기 주식을 다른 사람에게 넘기기로 계약하면 내는 공시입니다. 계약대로 주식이 넘어가면 최대주주가 바뀝니다. "
                                "목록의 금액은 이 계약으로 넘기는 주식의 대금입니다. 예정 지분율에는 새 최대주주가 이미 가졌거나 다른 방법으로 얻는 주식도 들어갑니다."),
    "controlling_stake_pledged": ("최대주주 변경을 수반하는 주식 담보 제공", "지배권",
                                  "최대주주가 자기 주식을 담보로 맡기면 내는 공시입니다. 빚을 갚지 못해 담보가 넘어가면 최대주주가 바뀔 수 있습니다. "
                                  "담보권 실행은 돈을 빌려준 쪽이 담보로 받은 주식을 넘겨받거나 파는 일입니다."),
    "control_dispute": ("경영권 분쟁 소송", "지배권",
                        "주주나 이사가 경영권을 두고 소송을 내면 기업이 이 공시를 냅니다. 임원 선임이나 해임을 다투는 소송이 많습니다."),
    "convertible_bond_issue": ("전환사채 발행 결정", "자금 조달",
                               "전환사채는 나중에 주식으로 바꿀 수 있는 채권입니다. 채권은 돈을 빌리면서 내주는 증서입니다. 기업이 전환사채를 발행해 돈을 빌리기로 하면 이 공시를 냅니다. "
                               "채권이 주식으로 바뀌면 주식 수가 늘어 기존 주주의 지분 비율이 줄어듭니다. "
                               "목록의 비율은 채권이 모두 주식으로 바뀔 때 새로 생기는 주식 수를 주식 총수와 견준 값입니다. "
                               "주식 총수에 새로 생기는 주식을 넣은 기업도 있고 넣지 않은 기업도 있어서 공시마다 기준이 다릅니다."),
    "rights_issue": ("유상증자 결정", "자금 조달",
                     "유상증자는 기업이 새 주식을 발행해 파는 일입니다. "
                     "새 주식을 특정한 상대에게 팔면 제3자배정, 기존 주주에게 팔면 주주배정, 누구에게나 팔면 일반공모라고 합니다. "
                     "공시 제목에는 이 구분이 없어서 조회 화면에서는 나누지 않습니다. "
                     "목록의 금액은 기업이 새 주식을 팔아 모으려는 돈이며 공시에 쓰임새별로 적힌 금액을 더한 값입니다. "
                     "목록의 비율은 새 주식 수를 기존 주식 수로 나눈 값입니다. 기업이 빚을 갚는 대신 새 주식을 주면 들어오는 돈이 없어서 비율만 나옵니다."),
    "capital_reduction": ("감자 결정", "자금 조달",
                          "감자는 기업이 자본금을 줄이는 일입니다. 액면 금액은 주식에 적힌 기준 금액입니다. 자본금은 발행한 주식 수에 액면 금액을 곱한 금액입니다. "
                          "기업은 주식을 합치거나 없애서 주식 수를 줄이기도 하고 액면 금액을 낮추기도 합니다. "
                          "감자비율은 주식 수나 액면 금액이 줄어드는 비율입니다. 감자비율이 90%이면 주식 수나 액면 금액이 원래의 10%만 남습니다."),
    "debt_guarantee": ("타인에 대한 채무보증", "보증과 대여",
                       "채무는 갚아야 할 빚입니다. 다른 기업이나 개인이 빚을 갚지 못하면 기업이 대신 갚겠다고 약속하는 결정입니다. "
                       "같은 그룹에 속한 기업(계열사)의 빚을 보증하는 경우처럼 평범한 일도 많습니다."),
    "lending": ("금전대여 결정", "보증과 대여", "기업이 다른 기업이나 개인에게 돈을 빌려주기로 한 결정입니다."),
    "collateral_for_others": ("타인에 대한 담보 제공", "보증과 대여", "기업이 다른 기업이나 개인의 빚에 자기 재산을 담보로 내놓는 결정입니다."),
    "debt_assumption": ("채무 인수", "보증과 대여", "기업이 다른 기업이나 개인의 빚을 대신 떠안는 결정입니다."),
    "business_suspension": ("영업정지", "영업",
                            "기업의 영업 전부나 주요 부분이 멈추면 내는 공시입니다. "
                            "목록의 금액은 기업이 멈추는 영업에서 올리던 매출액이며 보통 한 해 치입니다. 기업이 실제로 잃는 금액과는 다릅니다."),
    "customer_loss": ("거래처와의 거래 중단", "영업", "주요 거래처와 거래가 끊기면 내는 공시입니다. 정부나 공공기관의 입찰에 한동안 참가하지 못하게 된 기업도 이 공시를 냅니다. "
                      "목록의 금액은 기업이 그 거래처에서 올리던 매출액이며 보통 한 해 치입니다. 기업이 실제로 잃는 금액과는 다릅니다."),
    "embezzlement_suspected": ("횡령, 배임 혐의", TOLD_BY_THE_COMPANY,
                               "횡령은 임직원이 기업의 돈을 빼돌리는 일이고 배임은 임직원이 기업에 손해를 끼치는 일입니다. "
                               "기업이 스스로 혐의를 발견하거나 검찰이 임직원을 재판에 넘기면 기업이 이 공시를 냅니다. "
                               "이 공시가 나와도 아직 혐의 단계이며 법원이 혐의를 사실로 확정한 상태가 아닙니다. 그 뒤의 진행 상황도 같은 종류의 공시로 알립니다. "
                               "법원이 무죄를 선고했거나 경찰이 사건을 검찰에 넘기지 않기로 했다고(불송치) 알리는 공시도 있습니다. "
                               "목록에는 그런 결과를 적지 않고 혐의 금액만 적었습니다. 결과는 원문에 나옵니다. 자회사에서 생긴 횡령이나 배임 혐의도 이 공시로 알립니다."),
    "embezzlement_confirmed": ("횡령, 배임 사실 확인", TOLD_BY_THE_COMPANY,
                               "횡령이나 배임 사건에서 수사기관이나 법원이 내린 판단을 기업이 확인하고 내는 공시입니다. "
                               "1심, 2심, 3심 판결이 나올 때마다 공시를 따로 내기도 합니다. "
                               "유죄 판결뿐 아니라 무죄 판결이나 재판에 넘기지 않기로 한 결정도 이 공시로 알립니다. "
                               "죄가 인정되지 않은 결과만 알린 공시는 목록에 그 결과를 적고 후속 공시로 표시합니다. "
                               "1심이나 2심에서 나온 무죄 판결은 다음 재판에서 바뀔 수 있습니다. "
                               "이 공시는 횡령과 배임의 결과를 알리므로 같은 사람이 다른 죄로 받은 판결은 나오지 않을 수 있습니다. "
                               "불송치는 경찰이 사건을 검찰에 넘기지 않은 결정이고 불기소는 검찰이 사건을 재판에 넘기지 않은 결정입니다. "
                               "혐의없음은 수사기관이 죄가 되지 않거나 증거가 부족하다고 본 결정입니다. "
                               "공소기각은 법원이 유죄인지 무죄인지 가리지 않고 재판을 끝낸 결정입니다. "
                               "목록의 금액은 기업이 확인된 금액으로 적은 값이며 재판이 끝나기 전에 적은 금액도 있습니다. 자회사에서 확인된 횡령이나 배임도 이 공시로 알립니다."),
    "unfaithful_disclosure": ("불성실공시법인 지정", TAKEN_BY_THE_EXCHANGE,
                              "거래소는 공시 의무를 어긴 기업을 불성실공시법인으로 지정하고 벌점을 주거나 제재금을 물립니다. "
                              "공시를 제때 하지 않거나 거짓으로 하면 공시불이행입니다. 이미 한 공시를 뒤집으면 공시번복입니다. 공시한 내용을 크게 바꾸면 공시변경입니다."),
    "rehabilitation": ("회생절차, 파산, 부도", TOLD_BY_THE_COMPANY,
                       "회생절차는 법원이 빚을 조정해 기업을 살리는 절차입니다. "
                       "회생절차나 파산 신청이 법원에 들어가거나 법원이 회생절차를 시작하기로 하면 이 공시가 나옵니다. "
                       "기업이 어음이나 수표 대금을 제때 치르지 못해 부도가 나도 이 공시가 나옵니다."),
    "delisting_decision": ("상장폐지 결정", TAKEN_BY_THE_EXCHANGE, "거래소가 이 기업의 주식을 시장에서 빼기로 결정했다는 공시입니다. 상장폐지가 되면 거래소에서 그 주식을 사고팔 수 없습니다."),
    "delisting_cause": ("상장폐지 사유 발생", TAKEN_BY_THE_EXCHANGE,
                        "상장폐지 기준에 해당하는 사유가 생기면 나오는 공시입니다. "
                        "상장을 유지해도 되는지 따지는 심사(상장적격성 실질심사) 사유가 생기거나 기업이 심사 대상이 된 경우에도 나옵니다."),
    "managed_issue": ("관리종목 지정", TAKEN_BY_THE_EXCHANGE, "거래소는 상장폐지 우려가 있는 기업을 관리종목으로 지정합니다. 투자자에게 위험을 알리기 위한 제도입니다."),
    "rumour_halt": ("풍문 또는 보도로 인한 매매거래정지", TAKEN_BY_THE_EXCHANGE, "중요한 소문이나 보도가 사실인지 확인될 때까지 거래소가 주식 거래를 멈춥니다."),
    "investor_protection_halt": ("투자자 보호를 위한 매매거래정지", TAKEN_BY_THE_EXCHANGE, "투자자를 보호해야 한다고 판단하면 거래소가 주식 거래를 멈춥니다."),
    "accounting_violation": ("회계처리 기준 위반", TOLD_BY_THE_COMPANY,
                             "기업이 회계 기준을 어겨 증권선물위원회나 검찰의 조치를 받았다고 알리는 공시입니다. "
                             "증권선물위원회가 검찰에 고발하거나 통보한 경우, 임원 해임을 권고한 경우, 검찰이 재판에 넘긴 경우에 나옵니다. "
                             "증권선물위원회는 회계를 감독하는 정부 기구입니다."),
    "report_not_filed": ("사업보고서 미제출", TAKEN_BY_THE_EXCHANGE, "기업이 정해진 기한까지 사업보고서를 내지 않았다는 공시입니다."),
}
TERMS = {kind: {"label": label, "lane": lane, "plain": plain} for kind, (label, lane, plain) in KINDS.items()}  # as the page's data file holds them


def history_kind(title: str) -> str | None:
    """Where a title belongs in a 공시 이력, if anywhere: a 행동 공시 by the second title rules, a rights issue, or one of the two kinds of 주의 사건."""
    if REFILED.search(title):
        return None
    if behaviour_filing(title, rules=ALLOTMENT_RULES):
        return "rights_issue"  # the allotment method is not in the title, so it is not told apart here
    kind = behaviour_filing(title, rules=BEHAVIOUR_RULES_V2)
    if kind:
        return kind
    kind, flat = watch_event(title), "".join(title.split())
    if kind == "embezzlement":  # the page keeps an allegation apart from a confirmed fact (ADR 4003.07)
        return "embezzlement_confirmed" if "사실확인" in flat else "embezzlement_suspected"
    return None if kind and NOT_ITS_OWN_EVENT.search(flat) else kind  # a subsidiary's delisting would read as the parent's own


def follows_up(kind: str, title: str) -> bool:
    """Whether a 주의 사건 title is a later notice about a matter already announced, not a new one."""
    flat = "".join(title.split())
    return KINDS[kind][1] in WATCH_LANES and bool(LATER_NOTICE.search(flat) or (kind in HALTS and "기간변경" in flat))


def with_size(event: Sequence, size: str) -> list:
    """The event with this size. One that only tells that nobody was found guilty follows up an allegation too (ADR 4003.14)."""
    return [*event[:4], size, int(follows_up(event[1], event[2]) or size in CLEARED)]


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


def history_index(histories: Mapping) -> tuple[set[str], dict[str, tuple]]:
    """Identify each DART filing by receipt and retain its issuer and original event fields."""
    companies, receipts = set(), {}
    for company in histories["companies"]:
        code = company["stock_code"]
        if not code or code in companies:
            raise ValueError("missing or duplicate stock code")
        companies.add(code)
        for event in company["events"]:
            receipt = event[3]
            if not receipt or receipt in receipts:
                raise ValueError("missing or duplicate DART receipt")
            receipts[receipt] = (code, *event)
    return companies, receipts


def name_key(name: str) -> str:
    """What two spellings of one name share: spacing and letter case do not make a different name."""
    return "".join(name.split()).casefold()


def with_former_names(company: Mapping, names: Iterable[Sequence[str]]) -> dict:
    """The company with (name, last day, ...) entries added to its former names: latest first, each name once, never the one in use now."""
    found: dict[str, list[str]] = {}
    for entry in sorted([*company.get("old", ()), *names], key=lambda entry: entry[1]):
        found[name_key(entry[0])] = list(entry)
    found.pop(name_key(company["name"]), None)
    kept = {key: value for key, value in company.items() if key != "old"}
    return {**kept, "old": sorted(found.values(), key=lambda entry: entry[1], reverse=True)} if found else kept


def extended(histories: Mapping, rows: Iterable[Mapping], through: str) -> dict:
    """The histories with later filings added: what the daily refresh does to the public data file (ADR 4003.11).

    A company is found by its stock code, a filing already there is not added twice, and `through` becomes the last day covered.
    A name the listing no longer uses is kept as a former name, with the day of the filing that showed the new one (ADR 4003.12)."""
    companies = {company["stock_code"]: {**company, "events": list(company["events"])} for company in histories["companies"]}
    for row in sorted(rows, key=lambda row: (row["published_at"], row["receipt_no"])):
        company = companies.setdefault(row["stock_code"], {"name": row["company"], "stock_code": row["stock_code"], "events": []})
        before = company["name"]
        company.update(name=row["company"], market=row["market"])  # the latest filing names it
        if company["name"] != before:
            company = companies[row["stock_code"]] = with_former_names(company, [(before, row["published_at"])])
        kind = history_kind(row["title"])
        if kind and all(event[3] != row["receipt_no"] for event in company["events"]):
            company["events"].append([row["published_at"], kind, row["title"], row["receipt_no"], "", int(follows_up(kind, row["title"]))])
    listed = sorted(companies.values(), key=lambda company: (company["name"], company["stock_code"]))
    return {**histories, "period": [histories["period"][0], through],
            "companies": [{key: company[key] for key in ("name", "stock_code", "market", "old", "events") if key in company} for company in listed]}
