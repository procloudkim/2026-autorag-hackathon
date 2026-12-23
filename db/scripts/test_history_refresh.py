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
