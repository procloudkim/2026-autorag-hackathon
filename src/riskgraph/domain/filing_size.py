"""How large a filing's decision or event is, in one short line, read from the facts of the filing's own tables (ADR 4003.13)."""

import re
from collections.abc import Iterable
from decimal import Decimal

from riskgraph.domain.table_facts import Fact

SPACE = re.compile(r"\s|&cr;?")
CLEARED = {"무죄": "무죄", "불송치": "불송치", "불기소": "불기소", "공소기각": "공소기각", "혐의없음": "혐의없음", "무혐의": "혐의없음"}
# then the filing tells more than an outcome without guilt: a charge, a trial, a punishment, or an acquittal in part or sent back for a new trial
GUILTY = re.compile(r"유죄|징역|금고(\d|형)|실형|벌금|추징|몰수|집행유예|선고유예|구속|구공판|약식|(?<!불)(송치|기소)|(?<!\d)일부|무죄부분을?파기|환송(?!심)")
AROUND = re.compile(r"^[\d.\-]*[.\-](?=\D)|\([^()]*\)")  # the "2-1. " or "- " before the name of an item and the brackets in it


class Items:
    """The items of a form by their names from the outer group inwards, without spaces, numbering and brackets."""

    def __init__(self, facts: Iterable[Fact]):
        self.facts = [(">" + ">".join(AROUND.sub("", SPACE.sub("", label)) for label in (*fact.path, fact.key, fact.column) if label), fact)
                      for fact in facts]

    def all(self, name: str, unit: str | None) -> list[Decimal]:
        return [fact.number for path, fact in self.facts if fact.number is not None and fact.unit == unit and re.search(f">{name}$", path)]

    def one(self, name: str, unit: str | None = "원") -> Decimal | None:
        """The number of this item, or None when the form leaves it empty or holds different numbers under the one name."""
        numbers = set(self.all(name, unit))
        return numbers.pop() if len(numbers) == 1 else None


def plain(value: Decimal) -> str:
    """A number as a reader writes it: 12.10 is 12.1 and 5.0 is 5."""
    text = f"{value:,f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def won(value: Decimal) -> str:
    """An amount in the largest unit that fits, rounded so that a long list stays readable."""
    for size, name in ((10**12, "조 원"), (10**8, "억 원"), (10**4, "만 원")):
        scaled = value / size
        shown = round(scaled, 2 if scaled < 10 else 1 if scaled < 100 else 0)
        if shown >= 1:
            return plain(shown) + name
    return plain(value) + "원"


def agrees(ratio: Decimal, amount: Decimal, whole: Decimal) -> bool:
    """Whether a stated ratio is the amount over the whole, rounded or cut: less than one step of its last digit away."""
    return abs(amount / whole * 100 - ratio) < Decimal(1).scaleb(ratio.as_tuple().exponent)


def near(one: Decimal, other: Decimal, share: str = "0.02") -> bool:
    """Whether two numbers that should be equal are, apart from rounding. The first may be zero, when the form does not state it."""
    return abs(one - other) < other * Decimal(share)


def _part_of(name: str, amount: str, whole: str, ratio: str, what: str = ""):
    """The amount with the ratio the filing states. A ratio that the filing's own numbers contradict is left out."""
    def size(items: Items) -> str:
        money, base, stated = items.one(amount), items.one(whole), items.one(ratio, "%")
        if not money:
            return ""
        return what + won(money) + (f"({name}의 {plain(stated)}%)" if stated and base and agrees(stated, money, base) else "")
    return size


def _bond(items: Items) -> str:
    money, ratio = items.one("사채의권면총액"), items.one("전환에따라발행할주식>주식총수대비비율", "%")
    shares, price = items.one("전환에따라발행할주식>주식수", None), items.one("전환에관한사항>전환가액", None)
    converted = shares * price if shares and price else Decimal(0)
    others = [value for value in (converted, sum(items.all("자금조달의목적>[^>]+", "원"))) if value]
    if not money or others and not any(near(value, money) for value in others):
        return ""  # one filer wrote 500 billion won for a bond of 30 billion
    if not ratio or not near(converted, money):  # the ratio is not for the whole bond
        return won(money)
    before = items.one("기발행주식총수", "주")
    if before:  # filers count the new shares into the total or leave them out
        fits = any(near(shares / total * 100, ratio, "0.1") for total in (before, before + shares))
    else:
        fits = ratio != 100  # some write 100 because the whole bond can be converted
    return won(money) + (f"(모두 주식으로 바꾸면 새 주식은 주식 총수의 {plain(ratio)}%)" if fits else "")


def _new_shares(items: Items) -> str:
    """The form gives no total, so the money is added up over its purposes and the new shares are set against those there are.

    The ratio needs a second witness for the number of new shares, the shares allotted to each receiver or the stated price, since some
    filers write the price in place of the shares or the shares in place of the price. Shares given for a debt bring in no money."""
    if any(fact.number is None and fact.text.strip(" -") for path, fact in items.facts if re.search(">자금조달의목적>[^>]+$", path)):
        return ""  # an amount that cannot be read, such as "1 9,210,693,300", would be missing from the total
    money = sum(items.all("자금조달의목적>[^>]+", "원"))
    new, before = (sum(items.all(f"{name}>[^>]+", "주")) for name in ("신주의종류와수", "증자전발행주식총수"))
    if not new or before in (0, new, money) or before > 10**10:  # filers repeat another number or write the capital; no company has as many shares
        return won(money) if money else ""
    allotted, prices = sum(items.all("배정주식수", "주")), items.all("신주발행가액(>[^>]+)?>(보통|기타)주식", "원")
    # a public offering states the money without its costs, so the shares times the price are not exactly the money
    priced = money and (not prices or min(prices) * Decimal("0.8") < money / new < max(prices) * Decimal("1.2"))
    share = round(new / before * 100, 2) if allotted == new or priced else 0
    ratio = f"새 주식은 기존 주식 수의 {plain(share)}%" if share else ""
    return f"{won(money)}({ratio})" if money and ratio else won(money) if money else ratio


def _reduction(items: Items) -> str:
    """The stated ratio, as long as the shares or the capital fall by it: some state what is left, or the ratio for one holder's shares."""
    capital = [(Decimal(before[1].replace(",", "")), fact.number) for path, fact in items.facts
               if (before := re.search(r">감자전후자본금>([\d,]+)$", path))]  # the form puts the old amount where a name belongs
    for shares, note in (("보통주식?", ""), ("(기타주식|우선주)", "(우선주 등 기타주식)")):
        ratio = items.one(f"감자비율>{shares}", "%")
        if ratio:
            counts = [items.one(f"감자전후발행주식수>{shares}>{when}", "주") for when in ("감자전", "감자후")]
            # when the shares stay, their par value falls with the capital, and otherwise the capital of all shares says nothing about these
            falls = [100 - (after or 0) / before * 100 for before, after in (capital if counts[0] == counts[1] else [counts]) if before]
            return f"감자비율 {plain(ratio)}%{note}" if any(abs(fall - ratio) < Decimal("0.5") for fall in falls) else ""
    return ""


def _new_holder(items: Items) -> str:
    before, after = items.one("변경전>소유비율", "%"), items.one("변경후>소유비율", "%")
    return f"새 최대주주 지분율 {plain(after)}%(이전 최대주주 {plain(before)}%)" if before and after else ""


def _pledged_stake(items: Items) -> str:
    """The stake of today and what is left of it when every pledge is called in, as long as the share counts lead to the same rest."""
    now, left = items.one("공시일현재>지분율", "%"), items.one("담보권전부실행시>지분율", "%") or Decimal(0)
    owned, pledged = items.one("공시일현재>소유주식수", "주"), items.one("누적담보제공주식총수", "주")
    if not (now and owned and pledged) or abs(now * max(owned - pledged, 0) / owned - left) >= Decimal("0.5"):
        return ""
    return f"최대주주 지분율 {plain(now)}%, 담보권을 모두 실행하면 남는 지분율 {plain(left)}%"


def _sold_stake(items: Items) -> str:
    """The price, and the stake the form gives under the one who is to become the largest shareholder."""
    money, stake = items.one("계약내역>양수도대금"), items.one("예정소유비율", "%")
    return f"주식 대금 {won(money)}" + (f", 새 최대주주의 예정 지분율 {plain(stake)}%" if stake else "") if money else ""


def _penalty(items: Items) -> str:
    points, fine = items.one("부과벌점", None), items.one("공시위반제재금")
    return ", ".join(told for told in (points and f"벌점 {plain(points)}점", fine and f"제재금 {won(fine)}") if told)


def _confirmed(items: Items) -> str:
    """The amount that was confirmed. Without one, the outcome of the case when the filing only tells that nobody was found guilty."""
    told = SPACE.sub("", " ".join(fact.text for path, fact in items.facts if re.search(">(사실확인|사고발생)내용$", path)))
    outcome = re.search("|".join(CLEARED), told)
    return _confirmed_amount(items) or (CLEARED[outcome[0]] if outcome and not GUILTY.search(told) else "")


EMBEZZLED = "횡령등(금액|관련사항)>"
_confirmed_amount = _part_of("자기자본", EMBEZZLED + "(발생|사실확인)금액", EMBEZZLED + "자기자본", EMBEZZLED + "자기자본대비")
RULES = {
    "debt_guarantee": _part_of("자기자본", "채무보증내역>채무보증금액", "채무보증내역>자기자본", "채무보증내역>자기자본대비"),
    "lending": _part_of("자기자본", "(금전)?대여내역>대여금액", "(금전)?대여내역>자기자본", "(금전)?대여내역>자기자본대비"),
    "collateral_for_others": _part_of("자기자본", "담보제공내[역용]>담보설정금액", "담보제공내[역용]>자기자본", "담보제공내[역용]>자기자본대비"),
    "debt_assumption": _part_of("자기자본", "채무인수내역>(채무)?인수금액", "채무인수내역>자기자본", "채무인수내역>자기자본대비"),
    "embezzlement_suspected": _part_of("자기자본", EMBEZZLED + "(혐의)?발생금액", EMBEZZLED + "자기자본", EMBEZZLED + "자기자본대비", "혐의 금액 "),
    "embezzlement_confirmed": _confirmed,
    "business_suspension": _part_of("전체 매출액", "영업정지내역>영업정지금액", "영업정지내역>최근매출총액", "영업정지내역>매출액대비",
                                    "해당 영업의 매출액 "),
    "customer_loss": _part_of("전체 매출액", "(당해|해당)거래처에대한매출액", "최근(사업연도)?매출액", "매출액대비", "해당 거래처에서 올린 매출액 "),
    "convertible_bond_issue": _bond, "rights_issue": _new_shares, "capital_reduction": _reduction, "controlling_shareholder_change": _new_holder,
    "controlling_stake_pledged": _pledged_stake, "share_transfer_contract": _sold_stake, "unfaithful_disclosure": _penalty,
}


def size_of(kind: str, title: str, facts: Iterable[Fact]) -> str:
    """The size this filing states, or an empty text when its kind has none or its tables do not state it clearly."""
    size = RULES[kind](Items(facts)) if kind in RULES else ""
    return size.replace("(자기자본", "(자회사 자기자본") if "자회사" in title else size  # a holding company reports a subsidiary's case
