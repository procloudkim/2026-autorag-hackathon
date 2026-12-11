"""주의 기업 from filing titles: their watch events, the news check, 대응 묶음 with 비교군, and the comparison of 행동 공시."""

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
import re
from typing import NamedTuple

# 주의 키워드: one kind of 주의 사건 per pattern, matched on the title without spaces or correction markers.
WATCH_KEYWORDS = (
    ("embezzlement", re.compile(r"횡령ㆍ배임(혐의발생|사실확인|혐의진행사항)")),
    ("unfaithful_disclosure", re.compile(r"불성실공시법인지정(?!예고)")),
    ("rehabilitation", re.compile(r"회생절차개시(신청|결정)|파산신청|부도발생")),
    ("delisting_decision", re.compile(r"상장폐지결정")),
    ("delisting_cause", re.compile(r"상장폐지사유발생|형식적상장폐지|실질심사대상\(?사유발생|실질심사사유발생|실질심사대상결정")),
    ("managed_issue", re.compile(r"관리종목지정")),
    ("rumour_halt", re.compile(r"매매거래정지\(풍문또는보도")),
    ("investor_protection_halt", re.compile(r"매매거래정지(기간변경)?\(투자자보호")),
    ("accounting_violation", re.compile(r"회계처리기준위반")),
    ("report_not_filed", re.compile(r"사업보고서미제출")),
)
# A cause removed, a move between markets, a worry, a rejected or withdrawn filing, a question from the exchange
# and the exchange's own guidance notices are not events of the company.
NOT_AN_EVENT = re.compile(r"(?<!미)해소|해제|이전상장|미해당|제외|우려|기각|취하|조회공시요구|^기타시장안내|^투자유의안내")
# A first title of this sort continues something that began before the collected period.
FOLLOW_UP = re.compile(r"기간변경|진행사항|개선기간|이의신청|속개")
# Titles the fixed 주의 키워드 match although the event is not the listed company's own trouble: its shares leaving an overseas
# market, a delisting it chose itself, an event of a subsidiary. Found after the results (ADR 4002.21); the keywords stay as they are
# and this is used to narrow the fixed sets and to keep such titles off the public page.
NOT_ITS_OWN_EVENT = re.compile(r"해외증권시장|자진상장폐지|자회사의주요경영사항|종속회사의주요경영사항")
# The exchange asking about a rumour or a report: the official trace that news existed.
INQUIRY = re.compile(r"조회공시요구\(풍문또는보도\)(?!에대한답변)")
SHELL_COMPANY = re.compile(r"기업인수목적|스팩")  # their delisting on a failed merger is routine
WINDOW = 180  # days between a news date and a filing for the two to count as the same matter

# 행동 공시: forms whose title alone says what the company decided, matched on the title without spaces.
BEHAVIOUR_FORMS = (
    ("debt_guarantee", re.compile(r"^타인에대한채무보증결정")),
    ("lending", re.compile(r"^금전대여결정")),
    ("convertible_bond_issue", re.compile(r"전환사채권발행결정")),
    ("controlling_stake_pledged", re.compile(r"^최대주주변경을수반하는주식담보제공계약체결")),
    ("controlling_shareholder_change", re.compile(r"^최대주주변경")),
    ("control_dispute", re.compile(r"^소송등의제기ㆍ신청\(경영권분쟁소송\)")),
    ("business_suspension", re.compile(r"^주요사항보고서\(영업정지\)|^영업정지")),
    ("customer_loss", re.compile(r"^거래처와의거래중단")),
    ("debt_assumption", re.compile(r"^채무인수결정")),
    ("collateral_for_others", re.compile(r"^타인에대한담보제공결정")),
    ("capital_reduction", re.compile(r"감자결정")),
)
REFILED = re.compile(r"\[[^\]]*(정정|첨부)[^\]]*\]")  # a later version of a filing already counted
UNDONE = re.compile(r"해제|취소|철회|안내공시")           # a decision withdrawn, or the exchange's notice of one
SUBSIDIARY = re.compile(r"자회사의주요경영사항|종속회사의주요경영사항")
# The reference comparison of rights issues (ADR 4002.19): the method is not in the title, so a decision found to be a
# third-party allotment is retitled before the same counting runs with these two forms.
RIGHTS_ISSUE = re.compile(r"^주요사항보고서\(유상증자결정\)")  # the exchange's copy, titled 유상증자결정, has no answer in the API
THIRD_PARTY_TITLE = "제3자배정유상증자결정(증자방식조회)"  # no filing carries this title
ALLOTMENT_FORMS = (("third_party_allotment", re.compile("^" + re.escape(THIRD_PARTY_TITLE) + "$")), ("other_rights_issue", RIGHTS_ISSUE))
# The second title rules (ADR 4002.20), written after the results on a review's findings and used for a sensitivity run only.
BEHAVIOUR_FORMS_V2 = (
    ("debt_guarantee", re.compile(r"^타인(에대한|을위한)채무보증결정")),
    ("lending", re.compile(r"^금전대여결정")),
    ("convertible_bond_issue", re.compile(r"전환사채권발행결정")),
    ("controlling_stake_pledged", re.compile(r"^최대주주변경을수반하는주식담보제공계약체결")),
    ("share_transfer_contract", re.compile(r"^최대주주변경을수반하는주식양수도계약체결")),  # a contract signed, not yet a change
    ("controlling_shareholder_change", re.compile(r"^최대주주(인명목회사(·조합등)?의최대주주)?변경")),
    ("control_dispute", re.compile(r"^소송등의제기ㆍ신청\(경영권분쟁소송\)")),
    ("business_suspension", re.compile(r"^주요사항보고서\(영업정지\)|^영업정지")),
    ("customer_loss", re.compile(r"^거래처와의거래중단")),
    ("debt_assumption", re.compile(r"^채무인수결정")),
    ("collateral_for_others", re.compile(r"^타인에대한담보제공결정")),
    ("capital_reduction", re.compile(r"^(주요사항보고서\()?감자결정")),
)


class TitleRules(NamedTuple):
    forms: tuple[tuple[str, re.Pattern], ...]
    undone: re.Pattern = UNDONE
    never_undone: frozenset[str] = frozenset()  # kinds whose titles use those words for something else


BEHAVIOUR_RULES = TitleRules(BEHAVIOUR_FORMS)  # fixed before any result was seen (ADR 4002.15)
ALLOTMENT_RULES = TitleRules(ALLOTMENT_FORMS)
BEHAVIOUR_RULES_V2 = TitleRules(BEHAVIOUR_FORMS_V2, re.compile(UNDONE.pattern + "|연장|갱신"), frozenset({"control_dispute"}))
EXCHANGE_MARKET = {"8": "Y", "9": "K", "6": "N"}  # ninth digit of a receipt number: main board, KOSDAQ, KONEX


def _flat(title: str) -> str:
    return re.sub(r"\[[^\]]*\]|\s", "", title)


def watch_event(title: str) -> str | None:
    """The kind of 주의 사건 a title announces, if any."""
    flat = _flat(title)
    if NOT_AN_EVENT.search(flat):
        return None
    return next((kind for kind, pattern in WATCH_KEYWORDS if pattern.search(flat)), None)


def behaviour_filing(title: str, include_subsidiary: bool = False, rules: TitleRules = BEHAVIOUR_RULES) -> str | None:
    """The behaviour a title announces as the company's own first decision, if any."""
    if REFILED.search(title):
        return None
    flat = _flat(title)
    if SUBSIDIARY.search(flat) and not include_subsidiary:
        return None
    kind = next((kind for kind, pattern in rules.forms if pattern.search(flat)), None)
    return None if kind not in rules.never_undone and rules.undone.search(flat) else kind


def allotment_titles(filings: Iterable[tuple[str, str, str]], methods: Mapping[str, str],
                     every_candidate: bool = True) -> list[tuple[str, str]]:
    """A company's filings as (day, title), each first-filed rights-issue decision found to be a third-party allotment retitled.

    `filings` are (day, title, receipt number) and must reach past the window to the day the API was asked, or the latest
    versions are missed. `methods` holds the method under the receipt number of each decision's latest version, which is all
    the API gives. A decision never refiled is found by its own number.
    shortcut: titles do not say which decision a refiled version belongs to, so any later one may be its latest. All of them
    must be third-party, or with `every_candidate` off one is enough; read the filing bodies if the two bounds drift apart."""
    filings = sorted(filings)

    def own_decision(title: str) -> bool:
        return behaviour_filing(title, rules=ALLOTMENT_RULES) == "other_rights_issue"

    retitled = []
    for day, title, receipt in filings:
        if own_decision(title):
            found = [methods[receipt]] if receipt in methods else [
                methods[later] for later_day, later_title, later in filings
                if later_day >= day and later in methods and REFILED.search(later_title) and own_decision(REFILED.sub("", later_title))]
            third_party = ["제3자배정" in method for method in found]
            if third_party and (all(third_party) if every_candidate else any(third_party)):
                title = THIRD_PARTY_TITLE
        retitled.append((day, title))
    return retitled


def market_on(day: str, filings: Iterable[tuple[str, str]]) -> str | None:
    """The market a company was listed on just before a day, read from its last exchange filing before that day.

    `filings` are (published day, receipt number). Today's market would not do: a company delisted since then
    is marked as such now, which is knowledge from after the day."""
    before = sorted((published, receipt) for published, receipt in filings
                    if published < day and receipt[8:9] in EXCHANGE_MARKET)
    return EXCHANGE_MARKET[before[-1][1][8]] if before else None


def watch_companies(rows: Iterable[Mapping]) -> dict[str, dict]:
    """Per company: the first day and filing of each kind of 주의 사건. The name is today's; the stock code is stable.

    `left_censored` marks a company whose first collected title continues an earlier matter, so its true first
    day lies before the collected period."""
    found: dict[str, dict] = {}
    for row in sorted(rows, key=lambda row: (row["published_at"], row["receipt_no"])):
        kind = watch_event(row["title"])
        if not kind or SHELL_COMPANY.search(row["company"]):
            continue
        entry = found.setdefault(row["dart_corp_code"], {
            "company": row["company"], "stock_code": row.get("stock_code"), "market": row.get("market"),
            "first_event_day": row["published_at"],
            "left_censored": bool(FOLLOW_UP.search(_flat(row["title"]))), "events": {}})
        entry["events"].setdefault(kind, {"day": row["published_at"], "receipt_no": row["receipt_no"], "title": row["title"]})
    return found


def inquiries(rows: Iterable[Mapping]) -> dict[str, list[str]]:
    """Per stock code: the days the exchange asked about a rumour or a report."""
    asked: dict[str, set[str]] = {}
    for row in rows:
        if INQUIRY.search(_flat(row["title"])) and row.get("stock_code"):
            asked.setdefault(row["stock_code"], set()).add(row["published_at"])
    return {code: sorted(days) for code, days in sorted(asked.items())}


def _period(stated: str) -> tuple[date, date]:
    """A news date given as a day, a month or a year, as the span it covers."""
    parts = [int(part) for part in stated.split("-")]
    if len(parts) == 3:
        return date(*parts), date(*parts)
    if len(parts) == 2:
        following = date(parts[0] + parts[1] // 12, parts[1] % 12 + 1, 1)
        return date(parts[0], parts[1], 1), following - timedelta(days=1)
    return date(parts[0], 1, 1), date(parts[0], 12, 31)


def news_status(item: Mapping, companies: Mapping[str, dict], asked: Mapping[str, list[str]] | None = None) -> str:
    """Where a news item stands against the filings.

    confirmed: a 주의 사건 near the news date. inquiry_only: only a rumour inquiry near it. news_only: nothing
    filed. undated: the news item has no date, so nothing can be said about timing.
    Companies are renamed, so the stock code is matched when the item has one and the name only without."""
    if not item.get("event_day"):
        return "undated"
    start, end = _period(item["event_day"])

    def near(day: str) -> bool:
        return start - timedelta(days=WINDOW) <= date.fromisoformat(day) <= end + timedelta(days=WINDOW)

    core = lambda name: re.sub(r"\(주\)|주식회사|\s", "", name)  # noqa: E731
    code = item.get("stock_code")
    matched = [entry for entry in companies.values()
               if (entry.get("stock_code") == code if code else core(entry["company"]) == core(item["company"]))]
    if any(near(event["day"]) for entry in matched for event in entry["events"].values()):
        return "confirmed"
    return "inquiry_only" if any(near(day) for day in (asked or {}).get(code, [])) else "news_only"


def comparison_sample(watch: Mapping[str, dict], others: Mapping[str, dict], seed: int, size: int, earliest: str) -> list[dict]:
    """주의 기업 paired with 비교군 companies of the same market, chosen by seed before any result is seen.

    A watch company qualifies when its first event day is known and not before `earliest`, so that the look-back
    period lies inside what was collected. Each control takes its pair's first event day as its own cut-off."""
    import random

    chooser = random.Random(seed)
    eligible = sorted(code for code, entry in watch.items() if not entry["left_censored"] and entry["first_event_day"] >= earliest)
    pool: dict[str, list[str]] = {}
    for code in sorted(others):
        pool.setdefault(others[code]["market"], []).append(code)
    for codes in pool.values():
        chooser.shuffle(codes)
    pairs = []
    for code in chooser.sample(eligible, min(size, len(eligible))):
        controls = pool.get(watch[code]["market"], [])
        if not controls:
            continue
        control = controls.pop()
        pairs.append({"cut_off": watch[code]["first_event_day"],
                      "watch": {"corp_code": code, "company": watch[code]["company"], "stock_code": watch[code]["stock_code"]},
                      "control": {"corp_code": control, "company": others[control]["company"], "stock_code": others[control]["stock_code"]}})
    return pairs


def size_bands(assets: Mapping[str, int | None]) -> dict[str, int]:
    """Each company's fifth by total assets, 0 the smallest; -1 where the size is unknown."""
    known = sorted((value, code) for code, value in assets.items() if value is not None)
    bands = {code: -1 for code, value in assets.items() if value is None}
    bands.update({code: position * 5 // len(known) for position, (_, code) in enumerate(known)})
    return bands


# Kinds that mean lasting harm, as against a designation or a trading halt alone. Used only to report in layers.
SEVERE = frozenset({"embezzlement", "rehabilitation", "delisting_decision", "delisting_cause", "managed_issue",
                    "accounting_violation", "report_not_filed"})


def _profile(code: str, companies: Mapping[str, dict], cut_off: str) -> tuple[str | None, int]:
    """Market just before the cut-off day and asset band of the business year before it."""
    company = companies[code]
    return market_on(cut_off, company["filings"]), company["bands"].get(int(cut_off[:4]) - 1, -1)


def _window_start(cut_off: str, look_back: int) -> str:
    return str(date.fromisoformat(cut_off) - timedelta(days=look_back))


def risk_set(watch: str, companies: Mapping[str, dict], look_back: int) -> list[str]:
    """Companies that could serve as 비교군 for one 주의 기업: still without a watch event on its cut-off day.

    A candidate filed before the observation window began, was on the same market that day and in the same
    asset band. A company that becomes a watch company later is a candidate too: leaving it out would choose
    controls by what happened afterwards."""
    cut_off = companies[watch]["first_event_day"]
    window_start = _window_start(cut_off, look_back)
    profile = _profile(watch, companies, cut_off)
    eligible = []
    for code, company in companies.items():
        event_day = company["first_event_day"]
        if (code == watch or company["shell"] or company["left_censored"] or (event_day and event_day <= cut_off)
                or not any(day < window_start for day, _ in company["filings"])):
            continue
        if _profile(code, companies, cut_off) == profile:
            eligible.append(code)
    return sorted(eligible)


def matched_sets(companies: Mapping[str, dict], seed: int, controls: int, look_back: int,
                 earliest: str) -> tuple[list[dict], dict[str, int]]:
    """대응 묶음 for every 주의 기업 with a usable first event day, and how many were left out and why."""
    import random

    chooser, sets, left_out = random.Random(seed), [], {}
    watched = sorted((company["first_event_day"], code) for code, company in companies.items()
                     if company["first_event_day"] and not company["shell"])
    for cut_off, code in watched:
        company = companies[code]
        market, band = _profile(code, companies, cut_off)
        reason = ("first_day_unknown" if company["left_censored"] else "before_earliest" if cut_off < earliest
                  else "market_unknown" if market is None else None)
        candidates = [] if reason else risk_set(code, companies, look_back)
        reason = reason or (None if candidates else "no_candidate")
        if reason:
            left_out[reason] = left_out.get(reason, 0) + 1
            continue
        kinds = set(company["events"])
        named = lambda chosen: {"corp_code": chosen, "company": companies[chosen]["company"],  # noqa: E731
                                "stock_code": companies[chosen]["stock_code"]}
        sets.append({"cut_off": cut_off, "window_start": _window_start(cut_off, look_back),
                     "market": market, "band": band,
                     "stratum": "severe" if kinds & SEVERE else "unfaithful_only" if kinds == {"unfaithful_disclosure"} else "other",
                     "watch": named(code),
                     "controls": [named(chosen) for chosen in sorted(chooser.sample(candidates, min(controls, len(candidates))))]})
    return sets, dict(sorted(left_out.items()))


def behaviour_counts(filings: Iterable[tuple[str, str]], window_start: str, cut_off: str,
                     include_subsidiary: bool = False, rules: TitleRules = BEHAVIOUR_RULES) -> dict[str, int]:
    """How many 행동 공시 of each kind a company filed from the window's first day up to the day before the cut-off."""
    counts: dict[str, int] = {}
    for day, title in filings:
        kind = behaviour_filing(title, include_subsidiary, rules) if window_start <= day < cut_off else None
        if kind:
            counts[kind] = counts.get(kind, 0) + 1
    return counts


def mantel_haenszel(tables: Iterable[tuple[int, int, int, int]]) -> tuple[float | None, float | None]:
    """Common odds ratio over matched sets and the two-sided p-value of its test (continuity corrected).

    Each table is one set: (watch with, watch without, controls with, controls without). The ratio is None when
    no set has an unexposed watch company beside an exposed control; the p-value is None when nothing varies."""
    from math import erfc, sqrt

    ad = bc = observed = expected = variance = 0.0
    for a, b, c, d in tables:
        n = a + b + c + d
        if n < 2:
            continue
        ad, bc = ad + a * d / n, bc + b * c / n
        observed, expected = observed + a, expected + (a + b) * (a + c) / n
        variance += (a + b) * (c + d) * (a + c) * (b + d) / (n * n * (n - 1))
    if variance == 0:
        return None, None
    statistic = max(abs(observed - expected) - 0.5, 0) ** 2 / variance
    return (ad / bc if bc else None), erfc(sqrt(statistic / 2))


def benjamini_hochberg(p_values: Mapping[str, float | None], q: float) -> set[str]:
    """The hypotheses kept when the false discovery rate is held at q (Benjamini and Hochberg 1995)."""
    ranked = sorted((p, name) for name, p in p_values.items() if p is not None)
    passing = [rank for rank, (p, _) in enumerate(ranked, 1) if p <= rank / len(p_values) * q]
    return {name for _, name in ranked[:max(passing)]} if passing else set()


def comparison(sets: Iterable[Mapping], titles: Mapping[str, list[tuple[str, str]]],
               include_subsidiary: bool = False, rules: TitleRules = BEHAVIOUR_RULES) -> dict[str, dict]:
    """Per behaviour: how many 주의 기업 and 비교군 had it in their window, the yearly rate, and the matched test."""
    sets = list(sets)
    result = {}
    counted = [(one, [behaviour_counts(titles.get(member["corp_code"], []), one["window_start"], one["cut_off"], include_subsidiary, rules)
                      for member in (one["watch"], *one["controls"])]) for one in sets]
    years = sum((date.fromisoformat(one["cut_off"]) - date.fromisoformat(one["window_start"])).days / 365 for one in sets)
    control_years = sum((date.fromisoformat(one["cut_off"]) - date.fromisoformat(one["window_start"])).days / 365 * len(one["controls"])
                        for one in sets)
    for kind, _ in rules.forms:
        tables, watch_filings, control_filings = [], 0, 0
        for one, members in counted:
            watch, others = members[0].get(kind, 0), [member.get(kind, 0) for member in members[1:]]
            exposed = sum(count > 0 for count in others)
            tables.append((int(watch > 0), int(watch == 0), exposed, len(others) - exposed))
            watch_filings, control_filings = watch_filings + watch, control_filings + sum(others)
        odds_ratio, p_value = mantel_haenszel(tables)
        result[kind] = {"watch_with": sum(table[0] for table in tables), "watch": len(tables),
                        "control_with": sum(table[2] for table in tables), "controls": sum(table[2] + table[3] for table in tables),
                        "watch_per_year": round(watch_filings / years, 3) if years else None,
                        "control_per_year": round(control_filings / control_years, 3) if control_years else None,
                        "odds_ratio": odds_ratio, "p_value": p_value}
    return result


def narrowed(sets: Iterable[Mapping], keep) -> list[dict]:
    """대응 묶음 with only the members `keep(company code, set)` accepts, for a sensitivity check.

    A set goes when its 주의 기업 is not kept or no 비교군 is left. The fixed sets themselves are not changed."""
    kept = []
    for one in sets:
        controls = [control for control in one["controls"] if keep(control["corp_code"], one)]
        if keep(one["watch"]["corp_code"], one) and controls:
            kept.append({**one, "controls": controls})
    return kept
