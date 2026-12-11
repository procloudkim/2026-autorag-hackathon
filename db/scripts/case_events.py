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
)
CLEARED = re.compile(r"해소|해제|이전상장|미해당|제외")
WINDOW = 180  # days between a news date and a filing for the two to count as the same matter


def event(title: str) -> str | None:
    flat = re.sub(r"\[[^\]]*\]|\s", "", title)
    if CLEARED.search(flat):
        return None
    return next((name for name, pattern in EVENTS if pattern.search(flat)), None)


def companies(rows) -> dict[str, dict]:
    """Per company: the first day and filing of each kind of adverse event."""
    found = {}
    for row in sorted(rows, key=lambda row: row["published_at"]):
        kind = event(row["title"])
        if kind:
            entry = found.setdefault(row["dart_corp_code"], {"company": row["company"], "first_event_day": row["published_at"], "events": {}})
            entry["events"].setdefault(kind, {"day": row["published_at"], "receipt_no": row["receipt_no"], "title": row["title"]})
    return found


def news_status(item: dict, found: dict[str, dict]) -> str:
    """confirmed: an official event of that company near the news date; suspected: news only."""
    from datetime import date

    def near(day: str) -> bool:
        stated = item.get("event_day")
        if not stated:
            return True
        start = date.fromisoformat((stated + "-01")[:10])
        return abs((date.fromisoformat(day) - start).days) <= WINDOW

    core = lambda name: re.sub(r"\(주\)|주식회사|\s", "", name)  # noqa: E731
    matched = [entry for entry in found.values() if core(entry["company"]) == core(item["company"])]
    return "confirmed" if any(near(kind["day"]) for entry in matched for kind in entry["events"].values()) else "suspected"


def main():
    rows = []
    # Delisted companies sit in the "other" market class; leaving them out would drop the worst cases.
    for path in sorted(glob.glob(str(TITLES / "*.json")) + glob.glob(str(TITLES.with_name("titles-delisted") / "*.json"))):
        index = json.loads(Path(path).read_text(encoding="utf-8"))
        rows += [row for row in (dict(zip(index["fields"], values)) for values in index["rows"]) if row["stock_code"]]
    found = companies(rows)
    TARGET.write_text(json.dumps(found, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    kinds = [kind for entry in found.values() for kind in entry["events"]]
    print(json.dumps({"titles": len(rows), "listed_companies": len({row["dart_corp_code"] for row in rows}), "event_companies": len(found),
                      "of_them_delisted": sum(row["market"] == "E" for row in {row["dart_corp_code"]: row for row in rows if row["dart_corp_code"] in found}.values()),
                      **{name: kinds.count(name) for name, _ in EVENTS}}, ensure_ascii=False))
    if NEWS.is_file():
        for item in json.loads(NEWS.read_text(encoding="utf-8")):
            print(f"  {news_status(item, found):9s} {item['company']} / {item['type']} / {item['event_day']}")


if __name__ == "__main__":
    main()
