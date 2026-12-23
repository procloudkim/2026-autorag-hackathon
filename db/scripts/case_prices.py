"""Local retrospective windows for DART behaviour cases, separate from point-in-time evidence.

    .venv/bin/python -B db/scripts/case_prices.py
"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from bench_corpus import WORK, body_text, filing_versions
from case_history import FACTS
from case_sample import BACKFILL, COLLECTED, titles
from price_study import HISTORIES, ROOT, SPAN, daily_changes, load, study_status

from riskgraph.adapters.fact_store import reader
from riskgraph.domain.case_filings import case_receipt, link_case_filings
from riskgraph.domain.disclosure_history import history_index
from riskgraph.domain.filing import (
    apply_version,
    declared_first_day,
    names_first_filing,
)
from riskgraph.domain.price_window import around

TARGET = ROOT / ".scratch/case-prices/report.json"


def publications(day: str, raw: Path) -> list[dict]:
    cases = reader(FACTS, "fact_case_publications")(day=day)
    if not cases:
        raise ValueError("no behaviour cases in the selected snapshot")
    versions = filing_versions()
    for case in cases:
        apply_version(case, versions)
        if names_first_filing(case["form"]):
            archive = raw / f"{case_receipt(case['document_id'])}.zip"
            text, _ = body_text(archive.read_bytes())
            case["declared_first_day"] = declared_first_day(text, str(case["published_at"]))
    return cases


def price_window(calendar: list[str], series: tuple | None, day: str) -> tuple[str, dict | None]:
    if not calendar[0] <= day <= calendar[-1]:
        return "outside_calendar", None
    if not series:
        return "stock_absent", None
    return "in_range", around(calendar, *series, day, SPAN)


def report(cases: list, titles: list, histories: dict, calendar: list, stocks: dict, markets: dict) -> dict:
    _, receipts = history_index(histories)
    rows = link_case_filings(cases, titles, receipts)
    codes = {row["stock_code"] for row in rows}
    status = {}
    for company in histories["companies"]:
        code = company["stock_code"]
        if code in codes:
            status.update(study_status(company["events"], calendar, bool(stocks.get(code))))
    changes = {code: daily_changes(stocks[code], markets) for code in codes if stocks.get(code)}
    for row in rows:
        series = changes.get(row["stock_code"])
        for filing in (row["publication"], row["original"]):
            if filing:
                filing["study_status"] = status.get(filing["receipt_no"], "not_in_history")
                filing["price_status"], filing["window"] = price_window(calendar, series, filing["published_at"])
    return {"retrospective_only": True, "history_through": histories["period"][-1],
            "prices": [calendar[0], calendar[-1]], "span_trading_days": SPAN, "stock_codes": len(codes), "cases": rows}


def main():
    histories = json.loads(HISTORIES.read_text(encoding="utf-8"))
    cases = publications(histories["period"][-1], WORK / "raw")
    result = report(cases, titles(COLLECTED + BACKFILL), histories, *load())
    TARGET.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=TARGET.parent) as staging:
        draft = Path(staging) / TARGET.name
        draft.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")
        draft.chmod(0o600)
        draft.replace(TARGET)
    print(f"{len(cases)} cases written to {TARGET.name} for local retrospective analysis")


if __name__ == "__main__":
    main()
