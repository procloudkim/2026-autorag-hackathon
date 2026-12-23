import json
from datetime import date, timedelta

import price_study
import pytest


def test_disclosures_that_follow_another_within_the_window_are_left_out():
    days = [(10, "2022-01-14", "a"), (12, "2022-01-18", "b"), (17, "2022-01-25", "c"), (30, "2022-02-14", "d"), (37, "2022-02-23", "e")]
    assert [kind for _, _, kind in price_study.first_of_each_run(days, 7)] == ["a", "d"]


def test_reference_follows_the_stock_on_each_day_even_in_the_comparison_window(monkeypatch, tmp_path):
    days = [str(date(2023, 1, 1) + timedelta(days=i)) for i in range(90)]
    markets = {"KOSDAQ": dict.fromkeys(days, 1), "KOSPI": dict.fromkeys(days, 2)}
    stock = {day: (1, 1, "KOSDAQ") if i < 78 else (2, 1, "KOSPI") for i, day in enumerate(days)}
    data = {"companies": [{"stock_code": "X", "events": [[days[80], "test", "", "fixture", "", 0]]}],
            "kinds": {"test": {"label": "test", "lane": "test"}}}
    source, target = tmp_path / "input.json", tmp_path / "result.json"
    source.write_text(json.dumps(data))
    monkeypatch.setattr(price_study, "HISTORIES", source)
    monkeypatch.setattr(price_study, "TARGET", target)
    monkeypatch.setattr(price_study, "load", lambda: (days, {"X": stock}, markets))

    price_study.main()
    row = json.loads(target.read_text())["kinds"]["test"]
    for name in ("before", "on_the_day", "after", "usual", "before_minus_usual"):
        assert row[name]["median"] == 0, name


def test_a_chain_only_starts_again_after_a_gap_of_more_than_seven_trading_days():
    events = [(n, str(n), "event") for n in (10, 16, 22, 30)]
    assert [n for n, _, _ in price_study.first_of_each_run(events, 7)] == [10, 30]


def test_a_missing_weekday_does_not_shorten_the_trading_calendar(tmp_path, monkeypatch):


    monkeypatch.setattr(price_study, "PRICES", tmp_path)
    record = {"index": {"KOSPI": 0, "KOSDAQ": 1}, "stocks": {"A": [0, 1, "KOSPI"], "B": [1, 2, "KOSDAQ"]}}
    for day in ("2023-01-06", "2023-01-10"):
        (tmp_path / f"{day}.json").write_text(json.dumps(record))
    with pytest.raises(ValueError, match="2023-01-09"):
        price_study.load()
    (tmp_path / "2023-01-09.json").write_text("null")
    assert price_study.load()[0] == ["2023-01-06", "2023-01-10"]
    record["index"].pop("KOSDAQ")
    (tmp_path / "2023-01-10.json").write_text(json.dumps(record))
    with pytest.raises(ValueError, match="2023-01-10"):
        price_study.load()


def test_every_filing_is_either_counted_once_or_explained():
    days = [str(date(2023, 1, 1) + timedelta(days=i)) for i in range(20)]
    companies = [
        {"stock_code": "A", "events": [
            [days[0], "test", "", "1", "", 1],
            [days[2], "test", "", "2", "", 0],
            [days[3], "test", "", "3", "", 0],
            [days[-1], "test", "", "4", "", 0],
            ["2024-01-01", "test", "", "5", "", 0],
        ]},
        {"stock_code": "B", "events": [[days[1], "test", "", "6", "", 0]]},
    ]
    market = {"KOSPI": dict.fromkeys(days, 2)}
    series = {"A": {d: (2, 1, "KOSPI") for d in days if d != days[2]}}
    history = {"companies": companies, "kinds": {"test": {"label": "test", "lane": "test"}}}
    result = price_study.study(history, days, series, market)
    assert result["input_events"] == 6
    assert result["followups"] == result["outside_calendar"] == result["events_without_prices"] == 1
    assert result["disclosures"] == 2 and result["left_out_as_overlapping"] == 1
    row = result["kinds"]["test"]
    assert row["missing_on_the_day"] == row["incomplete_after"] == 1
    assert row["halted_on_the_day"] == row["no_trading_after"] == 0


def test_repeated_dart_receipt_cannot_be_joined_to_two_stocks():
    event = ["2023-08-18", "test", "title", "20230818000424", "", 0]
    companies = [{"stock_code": code, "events": [event]} for code in ("A", "B")]
    with pytest.raises(ValueError, match="receipt"):
        price_study.study({"companies": companies, "kinds": {}}, ["2023-08-18"], {}, {})


def test_comparison_window_has_its_own_quality_counts():
    group = price_study.new_group()
    day = price_study.around(["2023-08-18"], {}, {}, "2023-08-18")
    price_study.record_window(group, day, None)
    assert group["incomplete_usual"] == group["incomplete_before"] == group["incomplete_after"] == 1
    dates = [str(date(2023, 8, day)) for day in range(1, 9)]
    prior = price_study.around(dates, {}, {}, dates[-1])
    price_study.record_window(group, day, prior)
    assert group["missing_usual"] == 1 and group["no_trading_usual"] == 0


def test_receipts_keep_their_place_in_the_whole_company_history():
    days = [str(date(2023, 1, 1) + timedelta(days=i)) for i in range(31)]
    events = [[days[i], kind, "", receipt, "", 0] for i, kind, receipt in (
        (1, "other", "first"), (7, "case", "second"), (13, "case", "third"),
        (21, "case", "b"), (21, "case", "a"), (21, "other", "c"))]
    events.extend([[days[17], "other", "", "later", "", 1], ["2024-01-01", "case", "", "next", "", 0]])
    assert price_study.study_status(events, days, has_prices=True) == {
        "first": "disclosures", "second": "left_out_as_overlapping", "third": "left_out_as_overlapping",
        "a": "disclosures", "b": "left_out_as_overlapping", "c": "left_out_as_overlapping",
        "later": "followups", "next": "outside_calendar",
    }
    assert price_study.study_status(events, days, has_prices=False)["a"] == "events_without_prices"
