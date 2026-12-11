import history_refresh


def test_the_days_to_fetch_are_cut_into_weeks_that_end_on_the_last_day():
    assert history_refresh.weeks("2023-12-30", "2024-01-14") == [("2023-12-30", "2024-01-05"), ("2024-01-06", "2024-01-12"), ("2024-01-13", "2024-01-14")]
    assert history_refresh.weeks("2024-01-15", "2024-01-14") == []  # already up to date


def test_a_refresh_that_would_lose_companies_or_filings_is_refused():
    import pytest

    base = {"period": ["2019-01-02", "2023-12-29"], "companies": [{"events": [1, 2]}, {"events": []}]}
    history_refresh.checked(base, {"period": ["2019-01-02", "2024-01-05"], "companies": [{"events": [1, 2, 3]}, {"events": []}]})
    with pytest.raises(SystemExit):
        history_refresh.checked(base, {"period": ["2019-01-02", "2024-01-05"], "companies": [{"events": [1]}, {"events": []}]})
    with pytest.raises(SystemExit):
        history_refresh.checked(base, {"period": ["2019-01-02", "2024-01-05"], "companies": [{"events": [1, 2]}]})
