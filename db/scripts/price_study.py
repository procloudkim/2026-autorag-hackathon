"""Share-price movement around each kind of disclosure, against the market, from the downloaded exchange prices.

    .venv/bin/python -B db/scripts/price_study.py

Reads .scratch/prices (see price_fetch.py) and the public lookup's data file. Prints group figures only and writes them
to .scratch/prices-study.json: the exchange's terms do not allow passing its values on, so nothing here is committed.
"""

import json
import sys
from bisect import bisect_left
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from price_fetch import validate_day  # noqa: E402

from riskgraph.domain.disclosure_history import history_index  # noqa: E402
from riskgraph.domain.price_window import around, sign_test, summary  # noqa: E402

PRICES = ROOT / ".scratch/prices"
HISTORIES = ROOT / "deploy/history/data.json"
TARGET = ROOT / ".scratch/prices-study.json"
SPAN = 7
ISSUES = ("no_trading", "missing", "incomplete")
QUALITY = ("halted_on_the_day", "missing_on_the_day", *(f"{flag}_{period}" for period in ("before", "after") for flag in ISSUES))
USUAL_QUALITY = tuple(f"{flag}_usual" for flag in ISSUES)
EARLIER = 60  # trading days: the same company's window that ends this long before, as its own usual movement


def load() -> tuple[list[str], dict[str, dict], dict[str, dict]]:
    """The trading days, each stock's (change, volume) per day, and each market's index change per day."""
    calendar, stocks, markets = [], {}, {}
    files = sorted(PRICES.glob("*.json"))
    if not files:
        raise ValueError("no exchange files")
    first, last = date.fromisoformat(files[0].stem), date.fromisoformat(files[-1].stem)
    for offset in range((last - first).days + 1):
        current = first + timedelta(days=offset)
        if current.weekday() >= 5:
            continue
        day = str(current)
        path = PRICES / f"{day}.json"
        if not path.is_file():
            raise ValueError(f"missing exchange file for {day}")
        record = json.loads(path.read_text(encoding="utf-8"))
        if record is None:
            continue
        try:
            validate_day(record)
        except (ValueError, KeyError, IndexError, TypeError):
            raise ValueError(f"invalid exchange file for {day}") from None
        calendar.append(day)
        for code, (change, volume, market) in record["stocks"].items():
            stocks.setdefault(code, {})[day] = (change, volume, market)
        for market, change in record["index"].items():
            markets.setdefault(market, {})[day] = change
    if not calendar:
        raise ValueError("no trading days")
    return calendar, stocks, markets


def first_of_each_run(days: list[tuple], span: int) -> list[tuple]:
    """Retain the first disclosure in each chain, measuring gaps from the last disclosure seen."""
    kept: list[tuple] = []
    previous = None
    for item in sorted(days):
        if previous is None or item[0] - previous > span:
            kept.append(item)
        previous = item[0]
    return kept


def study_status(events: list, calendar: list[str], has_prices: bool) -> dict[str, str]:
    """Classify each receipt against the company's full history, including non-case filings."""
    status, eligible = {}, []
    for day, kind, _, receipt, _, followup in events:
        if followup:
            status[receipt] = "followups"
        elif not calendar[0] <= day <= calendar[-1]:
            status[receipt] = "outside_calendar"
        elif not has_prices:
            status[receipt] = "events_without_prices"
        else:
            # Receipt breaks ties only within the same trading day, publication day and kind.
            eligible.append((bisect_left(calendar, day), day, kind, receipt))
            status[receipt] = "left_out_as_overlapping"
    for _, _, _, receipt in first_of_each_run(eligible, SPAN):
        status[receipt] = "disclosures"
    return status


def new_group() -> dict:
    return {"before": [], "on_the_day": [], "after": [], "usual": [], "paired": [],
            **dict.fromkeys(QUALITY + USUAL_QUALITY, 0), "n": 0}


def record_window(group: dict, found: dict, usual: dict | None) -> None:
    group["n"] += 1
    for flag in QUALITY:
        group[flag] += found[flag]
    for name in ("before", "on_the_day", "after"):
        if found[name] is not None:
            group[name].append(found[name])
    for flag in ISSUES:
        group[f"{flag}_usual"] += usual[f"{flag}_before"] if usual else flag == "incomplete"
    if usual and usual["before"] is not None:
        group["usual"].append(usual["before"])
        if found["before"] is not None:
            group["paired"].append(round(found["before"] - usual["before"], 2))


def summarize_group(kind: dict, group: dict) -> dict:
    paired = group["paired"]
    p_value = sign_test(sum(value < 0 for value in paired), sum(value != 0 for value in paired))
    return {
        "label": kind["label"], "lane": kind["lane"], "disclosures": group["n"],
        **{name: group[name] for name in QUALITY + USUAL_QUALITY},
        **{name: summary(group[name]) for name in ("before", "on_the_day", "after", "usual")},
        "before_minus_usual": {**summary(paired), "sign_test_p": p_value},
    }


def daily_changes(prices: dict, markets: dict) -> tuple[dict, dict]:
    """Follow each day's listing market, even when a transfer falls inside the window."""
    market = {d: markets[board][d] for d, (_, _, board) in prices.items() if d in markets.get(board, {})}
    stock = {d: (change, volume) for d, (change, volume, _) in prices.items()}
    return stock, market


def study(histories: dict, calendar: list[str], stocks: dict, markets: dict) -> dict:
    kinds, groups = histories["kinds"], defaultdict(new_group)
    _, receipts = history_index(histories)
    counted = dict.fromkeys(("followups", "outside_calendar", "events_without_prices",
                            "companies_without_prices", "disclosures", "left_out_as_overlapping"), 0)
    for company in histories["companies"]:
        prices = stocks.get(company["stock_code"])
        status = study_status(company["events"], calendar, bool(prices))
        for reason in status.values():
            counted[reason] += 1
        counted["companies_without_prices"] += "events_without_prices" in status.values()
        if "disclosures" not in status.values():
            continue
        stock, market = daily_changes(prices, markets)
        for day, kind, _, receipt, _, _ in company["events"]:
            if status[receipt] != "disclosures":
                continue
            at = bisect_left(calendar, day)
            found = around(calendar, stock, market, day, SPAN)
            usual = around(calendar, stock, market, calendar[at - EARLIER], SPAN) if at >= EARLIER else None
            record_window(groups[kind], found, usual)
    return {
        "prices": [calendar[0], calendar[-1]], "span_trading_days": SPAN, "input_events": len(receipts), **counted,
        "kinds": {kind: summarize_group(kinds[kind], group) for kind, group in groups.items()},
    }


def main():
    histories = json.loads(HISTORIES.read_text(encoding="utf-8"))
    result = study(histories, *load())
    TARGET.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "kinds"}, ensure_ascii=False))
    for kind, row in sorted(result["kinds"].items(), key=lambda item: (item[1]["lane"], -item[1]["disclosures"])):
        b, u, a, d = row["before"], row["usual"], row["after"], row["before_minus_usual"]
        print(f"{row['lane']} | {row['label']} | n {row['disclosures']} | before {b['median']} [{b['q1']}, {b['q3']}] neg {b['share_negative']} (n {b['n']})"
              f" | usual {u['median']} (n {u['n']}) | diff {d['median']} lower {d['share_negative']} p {d['sign_test_p'] if d['sign_test_p'] is None else round(d['sign_test_p'], 4)} (n {d['n']}) | day0 {row['on_the_day']['median']} halted {row['halted_on_the_day']}"
              f" | after {a['median']} (n {a['n']}) none {row['no_trading_after']}")


if __name__ == "__main__":
    main()
