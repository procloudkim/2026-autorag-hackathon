import history_refresh


def test_the_days_to_fetch_are_cut_into_weeks_that_end_on_the_last_day():
    assert history_refresh.weeks("2023-12-30", "2024-01-14") == [("2023-12-30", "2024-01-05"), ("2024-01-06", "2024-01-12"), ("2024-01-13", "2024-01-14")]
    assert history_refresh.weeks("2024-01-15", "2024-01-14") == []  # already up to date


def test_a_refresh_that_would_lose_companies_or_filings_is_refused():
    import pytest

    def company(code, numbers):
        return {"stock_code": code, "events": [["2023-12-29", "test", "title", str(n), "", 0] for n in numbers]}

    base = {"period": ["2019-01-02", "2023-12-29"], "companies": [company("A", [1, 2]), company("B", [])]}
    period = ["2019-01-02", "2024-01-05"]
    history_refresh.checked(base, {"period": period, "companies": [company("A", [1, 2, 3]), company("B", [])]})
    with pytest.raises(SystemExit):
        history_refresh.checked(base, {"period": period, "companies": [company("A", [1]), company("B", [])]})
    with pytest.raises(SystemExit):
        history_refresh.checked(base, {"period": period, "companies": [company("A", [1, 2])]})


def test_same_count_cannot_hide_replaced_receipts_or_company_changes():
    import pytest

    def history(code, events):
        return {"period": ["2019-01-02", "2023-12-29"], "companies": [{"stock_code": code, "events": events}]}

    event = ["2023-08-18", "test", "title", "20230818000424", "", 0]
    base = history("006740", [event])
    assert history_refresh.checked(base, base) == base
    for output in [
        history("006740", [[*event[:3], "20230818000425", "", 0]]),
        history("other", [event]),
        history("006740", [["2023-08-17", *event[1:]]]),
        history("006740", [event, event]),
    ]:
        with pytest.raises(SystemExit):
            history_refresh.checked(base, output)


def test_every_run_merges_the_collected_former_names_even_when_there_is_no_day_to_fetch(tmp_path, monkeypatch):
    import json
    import sys

    def company(name, code, **more):
        return {"name": name, "stock_code": code, "market": "Y", **more, "events": []}

    collected = tmp_path / "company-old-names.json"
    collected.write_text(json.dumps({"006740": [["영풍제지", "2024-03-29", "20240329800001"]],
                                     "030210": [["KTB투자증권", "2022-03-30", "20220330800001"], ["케이티비투자증권", "2022-03-30", "20220324000001"]],
                                     "086450": [["동국제약", "2026-11-27", "20261127900001"]],          # the file still has this name
                                     "000010": [["가나", "2026-12-15", "20261215900001"]]}), encoding="utf-8")  # after the days the file covers
    monkeypatch.setattr(history_refresh, "OLD_NAMES", collected)
    monkeypatch.setattr(history_refresh.disclosure_index, "private_key", lambda: "unused")
    base, output = tmp_path / "base.json", tmp_path / "output.json"
    base.write_text(json.dumps({"period": ["2019-01-02", "2026-12-11"], "kinds": {}, "companies": [
        company("블루산업개발", "006740"), company("다올투자증권", "030210"), company("동국제약", "086450"), company("다라", "000010"),
        company("마바", "000020", old=[["사아", "2026-12-10"]])]}), encoding="utf-8")
    for source in (base, output):  # the second run starts from what the first one wrote
        monkeypatch.setattr(sys, "argv", ["history_refresh.py", str(source), str(output), "--through", "2026-12-11"])
        history_refresh.main()
        found = json.loads(output.read_text(encoding="utf-8"))
        assert found["period"] == ["2019-01-02", "2026-12-11"]
        assert {item["stock_code"]: item.get("old") for item in found["companies"]} == {
            "006740": [["영풍제지", "2024-03-29"]], "030210": [["KTB투자증권", "2022-03-30"], ["케이티비투자증권", "2022-03-30"]],
            "086450": None, "000010": None, "000020": [["사아", "2026-12-10"]]}


def test_the_file_in_the_repository_carries_the_collected_former_names():
    import json

    histories = json.loads((history_refresh.ROOT / "deploy/history/data.json").read_text(encoding="utf-8"))
    assert history_refresh.with_collected_names(histories) == histories  # else run history_refresh.py on it, with --through its last day
    assert {company["stock_code"]: company.get("old") for company in histories["companies"]}["006740"] == [["영풍제지", "2025-10-02"]]
