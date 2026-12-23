import json
from datetime import date, timedelta

import case_prices

DAYS = [str(date(2023, 5, 1) + timedelta(days=i)) for i in range(31) if i % 7 < 5]
TITLE = "금전대여결정"
OLD, NEW = "20230510000001", "20230522000001"
SOURCE = {"receipt_no": OLD, "stock_code": "001234", "dart_corp_code": "00123456", "title": TITLE, "published_at": DAYS[7]}
AMENDMENT = {**SOURCE, "receipt_no": NEW, "title": "[기재정정]" + TITLE, "published_at": DAYS[15]}
CASE = {"document_id": "DART-" + NEW, "corp_code": "00123456", "company": "가나", "form": AMENDMENT["title"],
        "behavior": "lending", "measure": "자기자본대비(%)", "value": 3.1, "published_at": date.fromisoformat(DAYS[15]),
        "decided_on": date.fromisoformat(DAYS[7]), "original_ids": ["DART-" + OLD]}
HISTORY = {"period": [DAYS[0], DAYS[-1]], "companies": [{"stock_code": "001234", "events": [
    [DAYS[2], "debt_guarantee", "타인에대한채무보증결정", "20230503000001", "", 0],
    [DAYS[7], "lending", TITLE, OLD, "", 0],
]}]}
STOCKS = {"001234": {day: (1, 1, "KOSPI") if i < 15 else (1, 1, "KOSDAQ") for i, day in enumerate(DAYS)}}
MARKETS = {"KOSPI": dict.fromkeys(DAYS, 0), "KOSDAQ": dict.fromkeys(DAYS, 2)}


def test_the_two_dates_have_separate_windows_and_do_not_add_to_the_type_level_study():
    report = case_prices.report([CASE], [SOURCE, AMENDMENT], HISTORY, DAYS, STOCKS, MARKETS)
    row, = report["cases"]
    filed, original = row["publication"], row["original"]
    assert (filed["study_status"], original["study_status"]) == ("not_in_history", "left_out_as_overlapping")
    assert filed["window"]["day0"] == DAYS[15] and original["window"]["day0"] == DAYS[7]
    assert [filed["window"][k] for k in ("before", "on_the_day", "after")] == [7, -1, -7]
    assert original["window"]["after"] == 7
    assert report["stock_codes"] == 1 and report["span_trading_days"] == 7


def test_a_confirmed_receipt_uses_the_publication_day_even_if_submitted_a_day_earlier():
    case = {**CASE, "decided_on": date.fromisoformat(DAYS[6]), "declared_first_day": DAYS[6],
            "first_receipt_no": OLD, "first_published_at": DAYS[7]}
    duplicate = {**SOURCE, "receipt_no": "20230510000002"}
    result, = case_prices.report([case], [SOURCE, AMENDMENT, duplicate], HISTORY, DAYS, STOCKS, MARKETS)["cases"]
    assert result["original_status"] == "linked"
    assert result["decided_on"] == result["declared_first_day"] == DAYS[6]
    assert result["original"]["window"]["day0"] == result["original"]["published_at"] == DAYS[7]
    assert result["publication"]["window"]["day0"] == DAYS[15]


def test_no_price_history_and_a_disclosure_before_the_calendar_are_not_zero_returns():
    report = case_prices.report([CASE], [SOURCE, AMENDMENT], HISTORY, DAYS[8:], {}, MARKETS)
    row, = report["cases"]
    assert row["original"]["price_status"] == "outside_calendar"
    assert row["publication"]["price_status"] == "stock_absent"
    assert row["publication"]["window"] is row["original"]["window"] is None
    earlier = case_prices.report([CASE], [SOURCE, AMENDMENT], HISTORY, DAYS[8:], STOCKS, MARKETS)
    assert earlier["cases"][0]["original"]["window"] is None


def test_local_file_is_separate_from_public_inputs_and_preserves_precise_source_ids(tmp_path, monkeypatch, capsys):
    history = tmp_path / "data.json"
    history.write_text(json.dumps(HISTORY))
    target = tmp_path / "private" / "report.json"
    monkeypatch.setattr(case_prices, "HISTORIES", history)
    monkeypatch.setattr(case_prices, "TARGET", target)
    monkeypatch.setattr(case_prices, "titles", lambda folders: [SOURCE, AMENDMENT])
    monkeypatch.setattr(case_prices, "reader", lambda database, name: lambda day: [CASE] if day == DAYS[-1] else [])
    monkeypatch.setattr(case_prices, "load", lambda: (DAYS, STOCKS, MARKETS))
    case_prices.main()
    data = json.loads(target.read_text())
    assert data["cases"][0]["document_id"] == "DART-" + NEW
    assert data["history_through"] == DAYS[-1] and data["retrospective_only"]
    assert history.read_text() == json.dumps(HISTORY)
    assert target.stat().st_mode & 0o077 == 0
    assert NEW not in capsys.readouterr().out


def test_a_report_reads_the_first_submission_date_in_the_correction_instead_of_the_restated_cover(tmp_path, monkeypatch):
    from zipfile import ZipFile

    case = {**CASE, "form": "[기재정정]주요사항보고서(전환사채권발행결정)", "decided_on": CASE["published_at"]}
    monkeypatch.setattr(case_prices, "reader", lambda database, name: lambda day: [case])
    with ZipFile(tmp_path / (NEW + ".zip"), "w") as archive:
        archive.writestr("doc.xml", "<p>2. 정정대상 공시서류의 최초제출일 : 2023년 5월 10일</p><p>금융위원회 귀중 2023년 5월 22일</p>")
    publication, = case_prices.publications(DAYS[-1], tmp_path)
    assert publication["declared_first_day"] == DAYS[7] and publication["decided_on"] == date(2023, 5, 22)


def test_an_empty_facts_snapshot_does_not_replace_a_saved_report(tmp_path, monkeypatch):
    import pytest

    history = tmp_path / "data.json"
    history.write_text(json.dumps(HISTORY))
    target = tmp_path / "report.json"
    target.write_text("previous")
    monkeypatch.setattr(case_prices, "HISTORIES", history)
    monkeypatch.setattr(case_prices, "TARGET", target)
    monkeypatch.setattr(case_prices, "reader", lambda database, name: lambda day: [])
    monkeypatch.setattr(case_prices, "titles", lambda folders: [SOURCE])
    monkeypatch.setattr(case_prices, "load", lambda: (DAYS, STOCKS, MARKETS))
    with pytest.raises(ValueError, match="no behaviour cases"):
        case_prices.main()
    assert target.read_text() == "previous"


def test_the_price_report_uses_the_dart_selector_for_a_filing_published_after_submission(tmp_path, monkeypatch):
    from zipfile import ZipFile

    receipt = "20230823000431"
    case = {**CASE, "document_id": "DART-" + receipt, "corp_code": None,
            "form": "[기재정정]주요사항보고서(전환사채권발행결정)", "published_at": date(2023, 8, 23)}
    monkeypatch.setattr(case_prices, "reader", lambda database, name: lambda day: [case])
    with ZipFile(tmp_path / (receipt + ".zip"), "w") as archive:
        archive.writestr("doc.xml", "<p>2. 정정대상 공시서류의 최초제출일 : 2023년 6월 22일</p>")
    row, = case_prices.publications("2023-08-23", tmp_path)
    assert row.get("first_receipt_no") == "20230622000511"
    assert row["declared_first_day"] == "2023-06-22" and row["first_published_at"] == "2023-06-23"
