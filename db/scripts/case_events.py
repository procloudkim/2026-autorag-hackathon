"""Pick the 주의 기업 from collected filing titles and check the news list against them."""

import glob
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from riskgraph.domain.watch_events import WATCH_KEYWORDS, inquiries, news_status, watch_companies  # noqa: E402

TITLES = ROOT / ".scratch/cases/titles"
NEWS = ROOT / ".scratch/cases/news-events.json"  # links and dates only, kept apart from the filing database
TARGET = ROOT / "db/seed/bench/event-companies.json"


def main():
    rows = []
    # Delisted companies sit in the "other" market class; leaving them out would drop the worst cases.
    for path in sorted(glob.glob(str(TITLES / "*.json")) + glob.glob(str(TITLES.with_name("titles-delisted") / "*.json"))):
        index = json.loads(Path(path).read_text(encoding="utf-8"))
        rows += [row for row in (dict(zip(index["fields"], values)) for values in index["rows"]) if row["stock_code"]]
    found, asked = watch_companies(rows), inquiries(rows)
    TARGET.with_name("rumour-inquiries.json").write_text(json.dumps(asked, ensure_ascii=False) + "\n", encoding="utf-8")
    TARGET.write_text(json.dumps(found, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    kinds = [kind for entry in found.values() for kind in entry["events"]]
    print(json.dumps({"titles": len(rows), "listed_companies": len({row["dart_corp_code"] for row in rows}), "event_companies": len(found), "companies_with_rumour_inquiry": len(asked),
                      "of_them_delisted": sum(row["market"] == "E" for row in {row["dart_corp_code"]: row for row in rows if row["dart_corp_code"] in found}.values()),
                      "left_censored": sum(entry["left_censored"] for entry in found.values()),
                      **{name: kinds.count(name) for name, _ in WATCH_KEYWORDS}}, ensure_ascii=False))
    if NEWS.is_file():
        for item in json.loads(NEWS.read_text(encoding="utf-8")):
            print(f"  {news_status(item, found, asked):12s} {item['company']} / {item['type']} / {item['event_day']}")


if __name__ == "__main__":
    main()
