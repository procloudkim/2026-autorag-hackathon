"""Pick 주의 사건 from filing titles, the 주의 기업 they belong to, and sort a news item against them."""

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
import re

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
# The exchange asking about a rumour or a report: the official trace that news existed.
INQUIRY = re.compile(r"조회공시요구\(풍문또는보도\)(?!에대한답변)")
SHELL_COMPANY = re.compile(r"기업인수목적|스팩")  # their delisting on a failed merger is routine
WINDOW = 180  # days between a news date and a filing for the two to count as the same matter


def _flat(title: str) -> str:
    return re.sub(r"\[[^\]]*\]|\s", "", title)


def watch_event(title: str) -> str | None:
    """The kind of 주의 사건 a title announces, if any."""
    flat = _flat(title)
    if NOT_AN_EVENT.search(flat):
        return None
    return next((kind for kind, pattern in WATCH_KEYWORDS if pattern.search(flat)), None)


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
