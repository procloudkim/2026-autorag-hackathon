"""Bring the public lookup's data file up to yesterday from OpenDART's filing list (ADR 4003.11).

    .venv/bin/python -B db/scripts/history_refresh.py deploy/history/data.json deploy/history/data.json

Needs only the standard library, so the daily workflow runs it without installing anything. The key is read from the
private path, as every other script here reads it, and is never printed.
"""

import argparse
import http.client
import json
import ssl
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import disclosure_index  # noqa: E402

from riskgraph.domain.disclosure_history import KINDS, extended, history_index, with_former_names  # noqa: E402

MARKETS = ("Y", "K", "E")  # the two boards, and E for companies no longer listed, which the list files apart
OLD_NAMES = ROOT / "db/seed/company-old-names.json"  # stock code -> [former name, last day, receipt number of the filing that says so]
FIELDS = ("dart_corp_code", "company", "stock_code", "market", "title", "receipt_no", "published_at")


def weeks(first_day: str, last_day: str) -> list[tuple[str, str]]:
    """The days from the first to the last, seven at a time: the list answers at most three months a call."""
    spans, start, end = [], date.fromisoformat(first_day), date.fromisoformat(last_day)
    while start <= end:
        spans.append((str(start), str(min(start + timedelta(days=6), end))))
        start += timedelta(days=7)
    return spans


def with_collected_names(histories: dict) -> dict:
    """The histories with the former names collected in this repository, as far as the last day they cover (ADR 4003.12)."""
    collected = json.loads(OLD_NAMES.read_text(encoding="utf-8"))
    return {**histories, "companies": [
        with_former_names(company, [(name, day) for name, day, _ in collected.get(company["stock_code"], ()) if day <= histories["period"][1]])
        for company in histories["companies"]]}


def checked(base: dict, found: dict) -> dict:
    """Refuse a result that lost a company or a filing, so a bad answer never replaces the public file."""
    try:
        old_codes, old = history_index(base)
        new_codes, new = history_index(found)
    except ValueError as exc:
        raise SystemExit("invalid disclosure history; nothing was written") from exc
    if (not old_codes <= new_codes or not old.items() <= new.items()
            or found["period"][0] != base["period"][0] or found["period"][1] < base["period"][1]):
        raise SystemExit("the refreshed file would lose or alter prior history; nothing was written")
    return found


def listed(key: str, market: str, kind: str, first_day: str, last_day: str, attempts: int = 4) -> tuple[list, dict]:
    """One query of the filing list. OpenDART now and then drops a connection, so a dropped one is asked again."""
    for attempt in range(attempts):
        connection = http.client.HTTPSConnection(disclosure_index.HOST, timeout=30, context=ssl.create_default_context())
        try:
            return disclosure_index.fetch_query(connection, key, market, kind, first_day, last_day)
        except (OSError, http.client.HTTPException):
            if attempt == attempts - 1:
                raise
            time.sleep(3 * (attempt + 1))
        finally:
            connection.close()
    raise AssertionError("unreachable")


def fetch(key: str, first_day: str, last_day: str) -> list[dict]:
    rows = []
    for market in MARKETS:
        for kind in disclosure_index.DISCLOSURE_TYPES:
            found, summary = listed(key, market, kind, first_day, last_day)
            if not summary["complete"]:
                raise SystemExit(f"OpenDART gave {summary['fetched']} of {summary['total_count']} filings for {first_day}; nothing was written")
            rows += [dict(zip(FIELDS, row)) for row in found if row[2]]  # a company without a stock code was never listed
            time.sleep(0.2)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base", type=Path, help="the data file to start from")
    parser.add_argument("output", type=Path, help="where to write the refreshed file")
    parser.add_argument("--through", default=str(datetime.now(ZoneInfo("Asia/Seoul")).date() - timedelta(days=1)),
                        help="last day to cover; yesterday in Seoul by default, since today's list is still growing")
    args = parser.parse_args()
    base = json.loads(args.base.read_text(encoding="utf-8"))
    spans = weeks(str(date.fromisoformat(base["period"][1]) + timedelta(days=1)), args.through)
    key, found, titles_read = disclosure_index.private_key(), base, 0
    # the names and explanations of the kinds follow this repository, so a wording fix reaches the site with the next refresh
    found = {**found, "kinds": {kind: {"label": label, "lane": lane, "plain": plain} for kind, (label, lane, plain) in KINDS.items()}}
    found = with_collected_names(found)
    for first_day, last_day in spans:  # written week by week, so a run that stops can go on from its own output
        rows = fetch(key, first_day, last_day)
        found, titles_read = checked(found, extended(found, rows, last_day)), titles_read + len(rows)
        args.output.write_text(json.dumps(found, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    if not spans:
        args.output.write_text(json.dumps(found, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    filings = lambda histories: sum(len(company["events"]) for company in histories["companies"])  # noqa: E731
    print(json.dumps({"from": base["period"][1], "through": found["period"][1], "weeks": len(spans), "titles_read": titles_read,
                      "companies": len(found["companies"]), "new_companies": len(found["companies"]) - len(base["companies"]),
                      "new_filings": filings(found) - filings(base)}))


if __name__ == "__main__":
    main()
