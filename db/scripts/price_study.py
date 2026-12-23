"""Share-price movement around each kind of disclosure, against the market, from the downloaded exchange prices.

    .venv/bin/python -B db/scripts/price_study.py

Reads .scratch/prices (see price_fetch.py) and the public lookup's data file. Prints group figures only and writes them
to .scratch/prices-study.json: the exchange's terms do not allow passing its values on, so nothing here is committed.
"""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from riskgraph.domain.price_window import around, sign_test, summary  # noqa: E402

PRICES = ROOT / ".scratch/prices"
HISTORIES = ROOT / "deploy/history/data.json"
TARGET = ROOT / ".scratch/prices-study.json"
SPAN = 7
EARLIER = 60  # trading days: the same company's window that ends this long before, as its own usual movement


def load() -> tuple[list[str], dict[str, dict], dict[str, dict]]:
    """The trading days, each stock's (change, volume) per day, and each market's index change per day."""
    calendar, stocks, markets = [], {}, {}
    for path in sorted(PRICES.glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record is None:
            continue
        day = path.stem
        calendar.append(day)
        for code, (change, volume, market) in record["stocks"].items():
            stocks.setdefault(code, {})[day] = (change, volume, market)
        for market, change in record["index"].items():
            markets.setdefault(market, {})[day] = change
    return calendar, stocks, markets


def first_of_each_run(days: list[tuple[int, str, str]], span: int) -> list[tuple[int, str, str]]:
    """A company's disclosures with those that follow another within `span` trading days left out, so windows do not overlap."""
    kept: list[tuple[int, str, str]] = []
    for item in sorted(days):
        if not kept or item[0] - kept[-1][0] > span:
            kept.append(item)
    return kept


def main():
    from bisect import bisect_left

    calendar, stocks, markets = load()
    histories = json.loads(HISTORIES.read_text(encoding="utf-8"))
    kinds, groups, counted = histories["kinds"], {}, {"companies_without_prices": 0, "disclosures": 0, "left_out_as_overlapping": 0}
    for company in histories["companies"]:
        prices = stocks.get(company["stock_code"])
        events = [(bisect_left(calendar, event[0]), event[0], event[1]) for event in company["events"]
                  if not event[5] and calendar[0] <= event[0] <= calendar[-1]]
        if not events:
            continue
        if prices is None:
            counted["companies_without_prices"] += 1
            continue
        kept = first_of_each_run(events, SPAN)
        counted["disclosures"] += len(kept)
        counted["left_out_as_overlapping"] += len(events) - len(kept)
        for at, day, kind in kept:
            market = markets[next((prices[d][2] for d in calendar[max(at - SPAN, 0):at + 1] if d in prices), "KOSDAQ")]
            stock = {d: prices[d][:2] for d in calendar[max(at - EARLIER - 2 * SPAN, 0):at + SPAN + 2] if d in prices}
            found = around(calendar, stock, market, day, SPAN)
            usual = around(calendar, stock, market, calendar[at - EARLIER], SPAN) if at >= EARLIER + SPAN else None
            group = groups.setdefault(kind, {"before": [], "on_the_day": [], "after": [], "usual": [], "paired": [], "halted_on_the_day": 0, "no_trading_after": 0, "n": 0})
            group["n"] += 1
            group["halted_on_the_day"] += found["on_the_day"] is None
            group["no_trading_after"] += found["after_traded"] == 0
            for name in ("before", "on_the_day", "after"):
                if found[name] is not None:
                    group[name].append(found[name])
            if usual and usual["before"] is not None:
                group["usual"].append(usual["before"])
                if found["before"] is not None:
                    group["paired"].append(round(found["before"] - usual["before"], 2))  # the same company, two months apart
    result = {"prices": [calendar[0], calendar[-1]], "span_trading_days": SPAN, **counted, "kinds": {}}
    for kind, group in groups.items():
        result["kinds"][kind] = {"label": kinds[kind]["label"], "lane": kinds[kind]["lane"], "disclosures": group["n"],
                                 "halted_on_the_day": group["halted_on_the_day"], "no_trading_after": group["no_trading_after"],
                                 **{name: summary(group[name]) for name in ("before", "on_the_day", "after", "usual")},
                                 "before_minus_usual": {**summary(group["paired"]),
                                                        "sign_test_p": sign_test(sum(value < 0 for value in group["paired"]), sum(value != 0 for value in group["paired"]))}}
    TARGET.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "kinds"}, ensure_ascii=False))
    for kind, row in sorted(result["kinds"].items(), key=lambda item: (item[1]["lane"], -item[1]["disclosures"])):
        b, u, a, d = row["before"], row["usual"], row["after"], row["before_minus_usual"]
        print(f"{row['lane']} | {row['label']} | n {row['disclosures']} | before {b['median']} [{b['q1']}, {b['q3']}] neg {b['share_negative']} (n {b['n']})"
              f" | usual {u['median']} (n {u['n']}) | diff {d['median']} lower {d['share_negative']} p {d['sign_test_p'] if d['sign_test_p'] is None else round(d['sign_test_p'], 4)} (n {d['n']}) | day0 {row['on_the_day']['median']} halted {row['halted_on_the_day']}"
              f" | after {a['median']} (n {a['n']}) none {row['no_trading_after']}")


if __name__ == "__main__":
    main()
