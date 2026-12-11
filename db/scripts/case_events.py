"""Pick the companies with an adverse official event from collected filing titles, and check news items against them."""

import glob
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
TITLES = ROOT / ".scratch/cases/titles"
NEWS = ROOT / ".scratch/cases/news-events.json"  # links and dates only, kept apart from the filing database
TARGET = ROOT / "db/seed/bench/event-companies.json"
EVENTS = (
    ("embezzlement", re.compile(r"횡령ㆍ배임(혐의발생|사실확인)")),
    ("unfaithful_disclosure", re.compile(r"불성실공시법인지정(?!예고)")),
    ("rehabilitation", re.compile(r"회생절차개시(신청|결정)|파산신청|부도발생")),
    ("delisting_cause", re.compile(r"상장폐지사유발생|형식적상장폐지|상장적격성실질심사(대상결정|사유발생)")),
    ("managed_issue", re.compile(r"관리종목지정(?!우려|해제)")),
    ("rumour_halt", re.compile(r"매매거래정지\(풍문또는보도")),
    ("investor_protection_halt", re.compile(r"매매거래정지(기간변경)?\(투자자보호")),
    ("accounting_violation", re.compile(r"회계처리기준위반")),
    ("report_not_filed", re.compile(r"사업보고서미제출")),
)
# The exchange asking a company about a rumour or a report: the official trace that news existed.
INQUIRY = re.compile(r"조회공시요구\(풍문또는보도\)(?!에대한답변)")
CLEARED = re.compile(r"해소|해제|이전상장|미해당|제외")
WINDOW = 180  # days between a news date and a filing for the two to count as the same matter


def event(title: str) -> str | None:
    flat = re.sub(r"\[[^\]]*\]|\s", "", title)
    if CLEARED.search(flat):
        return None
    return next((name for name, pattern in EVENTS if pattern.search(flat)), None)


def companies(rows) -> dict[str, dict]:
    """Per company: the first day and filing of each kind of adverse event. The name is today's; the stock code is stable."""
    found = {}
    for row in sorted(rows, key=lambda row: row["published_at"]):
        kind = event(row["title"])
        if kind:
            entry = found.setdefault(row["dart_corp_code"], {"company": row["company"], "stock_code": row.get("stock_code"),
                                                             "first_event_day": row["published_at"], "events": {}})
            entry["events"].setdefault(kind, {"day": row["published_at"], "receipt_no": row["receipt_no"], "title": row["title"]})
    return found


def inquiries(rows) -> dict[str, list[str]]:
    """Per stock code: the days the exchange asked about a rumour or a report."""
    asked = {}
    for row in rows:
        if INQUIRY.search(re.sub(r"\[[^\]]*\]|\s", "", row["title"])) and row.get("stock_code"):
            asked.setdefault(row["stock_code"], []).append(row["published_at"])
    return {code: sorted(set(days)) for code, days in sorted(asked.items())}


def news_status(item: dict, found: dict[str, dict], asked: dict[str, list[str]] | None = None) -> str:
    """confirmed: an adverse filing near the news date; inquiry_only: only a rumour inquiry; news_only: nothing filed.

    Companies are renamed, so a stock code on the news item is matched first and the name only without one."""
    from datetime import date

    def near(day: str) -> bool:
        stated = item.get("event_day")
        if not stated:
            return True
        start = date.fromisoformat((stated + "-01")[:10])
        return abs((date.fromisoformat(day) - start).days) <= WINDOW

    core = lambda name: re.sub(r"\(주\)|주식회사|\s", "", name)  # noqa: E731
    code = item.get("stock_code")
    matched = [entry for entry in found.values()
               if (entry.get("stock_code") == code if code else core(entry["company"]) == core(item["company"]))]
    if any(near(kind["day"]) for entry in matched for kind in entry["events"].values()):
        return "confirmed"
    return "inquiry_only" if any(near(day) for day in (asked or {}).get(code, [])) else "news_only"


def main():
    rows = []
    # Delisted companies sit in the "other" market class; leaving them out would drop the worst cases.
    for path in sorted(glob.glob(str(TITLES / "*.json")) + glob.glob(str(TITLES.with_name("titles-delisted") / "*.json"))):
        index = json.loads(Path(path).read_text(encoding="utf-8"))
        rows += [row for row in (dict(zip(index["fields"], values)) for values in index["rows"]) if row["stock_code"]]
    found, asked = companies(rows), inquiries(rows)
    TARGET.with_name("rumour-inquiries.json").write_text(json.dumps(asked, ensure_ascii=False) + "\n", encoding="utf-8")
    TARGET.write_text(json.dumps(found, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    kinds = [kind for entry in found.values() for kind in entry["events"]]
    print(json.dumps({"titles": len(rows), "listed_companies": len({row["dart_corp_code"] for row in rows}), "event_companies": len(found), "companies_with_rumour_inquiry": len(asked),
                      "of_them_delisted": sum(row["market"] == "E" for row in {row["dart_corp_code"]: row for row in rows if row["dart_corp_code"] in found}.values()),
                      **{name: kinds.count(name) for name, _ in EVENTS}}, ensure_ascii=False))
    if NEWS.is_file():
        for item in json.loads(NEWS.read_text(encoding="utf-8")):
            print(f"  {news_status(item, found, asked):12s} {item['company']} / {item['type']} / {item['event_day']}")


if __name__ == "__main__":
    main()
