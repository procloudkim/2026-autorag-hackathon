"""Bring the public lookup's data file up to yesterday from OpenDART's filing list (ADR 4003.11).

    .venv/bin/python -B db/scripts/history_refresh.py deploy/history/data.json deploy/history/data.json

The list needs only the standard library. The sizes of new filings are read from their bodies (ADR 4003.13), which needs
beautifulsoup4; a body that cannot be read leaves the size empty and never holds up the list. The key is read from the private
path, as every other script here reads it, and is never printed.
"""

import argparse
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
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

import bench_corpus  # noqa: E402
import disclosure_index  # noqa: E402
from filing_sizes import HISTORIES, size_in  # noqa: E402

from riskgraph.domain.disclosure_history import TERMS, extended, history_index, with_former_names, with_size  # noqa: E402
from riskgraph.domain.filing_size import RULES  # noqa: E402

MARKETS = ("Y", "K", "E")  # the two boards, and E for companies no longer listed, which the list files apart
OLD_NAMES = ROOT / "db/seed/company-old-names.json"  # stock code -> [former name, last day, receipt number of the filing that says so]
DAYS_LEFT_OPEN = 30  # the last days of this repository's file, whose bodies may not all have been there when it was filled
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


def with_sizes(histories: dict, sizes: Mapping[str, str]) -> dict:
    """The histories with the size text of each filing that is named here, by receipt number."""
    return {**histories, "companies": [
        {**company, "events": [with_size(event, sizes.get(event[3], event[4])) for event in company["events"]]}
        for company in histories["companies"]]}


def open_since(reviewed: dict) -> str:
    """The first day whose bodies the daily run asks for. A filing before it that has no size in this repository's file states none."""
    return str(date.fromisoformat(reviewed["period"][1]) - timedelta(days=DAYS_LEFT_OPEN))


def reviewed_sizes(reviewed: dict) -> dict[str, str]:
    """The size text of every filing in this repository's file, an empty one too, so that a size withdrawn here leaves the site."""
    return {event[3]: event[4] for company in reviewed["companies"] for event in company["events"]}


def unsized(histories: dict, since: str) -> list[tuple[str, str, str]]:
    """The kind, title and receipt number of each filing from this day on that lacks the size it should state, the newest first."""
    wanted = [event for company in histories["companies"] for event in company["events"] if event[1] in RULES and not event[4] and event[0] >= since]
    return [tuple(event[1:4]) for event in sorted(wanted, key=lambda event: event[0], reverse=True)]


def read_sizes(filings: Iterable[tuple[str, str, str]], get: Callable[[str], bytes], pause: float = 0.2, seconds: float = 300) -> tuple[dict, Counter]:
    """The sizes in the bodies of these filings, and how often each problem came up. The day's list never waits longer than `seconds`."""
    sizes, problems, end = {}, Counter(), time.monotonic() + seconds
    for kind, title, receipt in filings:
        if time.monotonic() >= end:
            problems["not_asked"] += 1
            continue
        try:
            sizes[receipt] = size_in(kind, title, get(receipt))
        except Exception as problem:  # whatever is wrong with one body, the list goes on and the next run asks for it again
            problems[type(problem).__name__] += 1
        time.sleep(pause)
    return {receipt: size for receipt, size in sizes.items() if size}, problems


def checked(base: dict, found: dict) -> dict:
    """Refuse a result that lost a company, a filing, a size or a follow-up mark, so a bad answer never replaces the public file.

    The text of a size may change, since an empty one is filled later and the wording follows this repository."""
    try:
        old_codes, old = history_index(base)
        new_codes, new = history_index(found)
    except ValueError as exc:
        raise SystemExit("invalid disclosure history; nothing was written") from exc
    alike = lambda event, later: event[:5] == later[:5] and (later[5] or not event[5]) and later[6] >= event[6]  # noqa: E731
    if (not old_codes <= new_codes or not all(receipt in new and alike(event, new[receipt]) for receipt, event in old.items())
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
    found = {**found, "kinds": TERMS}
    reviewed = json.loads(HISTORIES.read_text(encoding="utf-8"))
    found = with_sizes(with_collected_names(found), reviewed_sizes(reviewed))
    for first_day, last_day in spans:  # written week by week, so a run that stops can go on from its own output
        rows = fetch(key, first_day, last_day)
        found, titles_read = checked(found, extended(found, rows, last_day)), titles_read + len(rows)
        args.output.write_text(json.dumps(found, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    wanted = unsized(found, open_since(reviewed))
    sizes, problems = read_sizes(wanted, bench_corpus.official_get(key))
    found = checked(found, with_sizes(found, sizes))
    args.output.write_text(json.dumps(found, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    filings = lambda histories: sum(len(company["events"]) for company in histories["companies"])  # noqa: E731
    print(json.dumps({"from": base["period"][1], "through": found["period"][1], "weeks": len(spans), "titles_read": titles_read,
                      "companies": len(found["companies"]), "new_companies": len(found["companies"]) - len(base["companies"]),
                      "new_filings": filings(found) - filings(base),
                      "bodies_asked": len(wanted), "new_sizes": len(sizes), "problems": problems}))


if __name__ == "__main__":
    main()
