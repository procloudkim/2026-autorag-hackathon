"""Collect a market-wide OpenDART filing index for one fixed window.

Only public list metadata is kept: company code and name, market, report title, receipt number
and receipt date. The credential is read from the private path and never printed or stored.

    .venv/bin/python -B db/scripts/disclosure_index.py --start 2023-08-18 --end 2023-08-31 \
        --output db/seed/opendart-disclosure-index.json
"""

import argparse
from datetime import date, datetime, timezone
import http.client
import importlib.util
import json
from pathlib import Path
import re
import ssl
from urllib.parse import urlencode

HOST = "opendart.fss.or.kr"
ENDPOINT = "https://opendart.fss.or.kr/api/list.json"
MAX_RESPONSE = 4 * 1024 * 1024
MAX_PAGES = 40
MARKETS = {"Y": "유가증권", "K": "코스닥"}
DISCLOSURE_TYPES = {"B": "주요사항보고", "D": "지분공시", "I": "거래소공시"}


def private_key() -> str:
    spec = importlib.util.spec_from_file_location("opendart_list", Path(__file__).with_name("opendart_list.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.read_key(Path.home())


def filing_row(item: dict, market: str) -> list | None:
    code, name, title = item.get("corp_code"), item.get("corp_name"), item.get("report_nm")
    receipt, day, stock = item.get("rcept_no"), item.get("rcept_dt"), item.get("stock_code") or ""
    if not (isinstance(code, str) and re.fullmatch(r"[0-9]{8}", code) and isinstance(name, str) and name.strip()
            and isinstance(title, str) and title.strip() and isinstance(receipt, str)
            and re.fullmatch(r"[0-9]{14}", receipt) and isinstance(day, str) and re.fullmatch(r"[0-9]{8}", day)):
        return None
    published = date(int(day[:4]), int(day[4:6]), int(day[6:])).isoformat()
    return [code, name.strip()[:80], stock.strip()[:6], market, " ".join(title.split())[:160], receipt, published]


def fetch_query(connection, key: str, market: str, kind: str, start: str, end: str) -> tuple[list, dict]:
    rows, total, page, pages = [], 0, 1, 1
    while page <= min(pages, MAX_PAGES):
        query = urlencode({"crtfc_key": key, "corp_cls": market, "pblntf_ty": kind, "bgn_de": start.replace("-", ""),
                           "end_de": end.replace("-", ""), "last_reprt_at": "N", "page_no": str(page), "page_count": "100"})
        connection.request("GET", "/api/list.json?" + query, headers={
            "Accept": "application/json", "User-Agent": "Mozilla/5.0 (compatible; disclosure-index/1.0)"})
        response = connection.getresponse()
        raw = response.read(MAX_RESPONSE + 1)
        if response.status != 200 or len(raw) > MAX_RESPONSE:
            raise ValueError("unexpected list response")
        document = json.loads(raw)
        status = document.get("status")
        if status == "013":
            break
        if status != "000" or not isinstance(document.get("list"), list):
            raise ValueError("list request was not accepted")
        total, pages = int(document["total_count"]), int(document["total_page"])
        rows.extend(row for row in (filing_row(item, market) for item in document["list"]) if row)
        page += 1
    return rows, {"market": market, "disclosure_type": kind, "total_count": total, "fetched": len(rows),
                  "complete": len(rows) == total}


def collect(start: str, end: str) -> dict:
    key = private_key()
    connection = http.client.HTTPSConnection(HOST, timeout=20, context=ssl.create_default_context())
    connection.set_debuglevel(0)
    rows, queries = [], []
    try:
        for market in MARKETS:
            for kind in DISCLOSURE_TYPES:
                fetched, summary = fetch_query(connection, key, market, kind, start, end)
                rows.extend(fetched)
                queries.append(summary)
    finally:
        connection.close()
    unique = {row[5]: row for row in rows}
    ordered = sorted(unique.values(), key=lambda row: (row[6], row[5]))
    return {
        "source": "금융감독원 OpenDART 공시검색", "endpoint": ENDPOINT, "period_start": start, "period_end": end,
        "markets": MARKETS, "disclosure_types": DISCLOSURE_TYPES, "queries": queries,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fields": ["dart_corp_code", "company", "stock_code", "market", "title", "receipt_no", "published_at"],
        "row_count": len(ordered), "rows": ordered,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    start, end = date.fromisoformat(args.start).isoformat(), date.fromisoformat(args.end).isoformat()
    try:
        index = collect(start, end)
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        print(json.dumps({"status": "failed"}))
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "row_count": index["row_count"], "queries": index["queries"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
