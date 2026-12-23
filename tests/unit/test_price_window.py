from riskgraph.domain.price_window import around, summary

CALENDAR = [f"2022-03-{day:02d}" for day in (1, 2, 3, 4, 7, 8, 9, 10, 11, 14, 15, 16, 17, 18, 21, 22, 23, 24, 25, 28, 29, 30, 31)]
MARKET = {day: 0.5 for day in CALENDAR}


def test_the_days_before_and_after_a_disclosure_are_measured_against_the_market():
    stock = {day: (-0.5, 1000) for day in CALENDAR}  # one point under the market every day
    found = around(CALENDAR, stock, MARKET, "2022-03-15", span=7)
    assert found["day0"] == "2022-03-15"
    assert (found["before"], found["before_traded"]) == (-7.0, 7)   # 2022-03-04 to 2022-03-14
    assert found["on_the_day"] == -1.0
    assert (found["after"], found["after_traded"]) == (-7.0, 7)     # 2022-03-16 to 2022-03-24


def test_a_disclosure_on_a_closed_day_counts_from_the_next_trading_day():
    stock = {day: (0.5, 1000) for day in CALENDAR}
    assert around(CALENDAR, stock, MARKET, "2022-03-12", span=7)["day0"] == "2022-03-14"  # a Saturday


def test_halted_days_are_counted_apart_and_a_window_with_too_few_traded_days_gives_no_figure():
    stock = {day: (-0.5, 1000) for day in CALENDAR}
    for day in CALENDAR[CALENDAR.index("2022-03-15"):]:
        stock[day] = (0.0, 0)  # trading stopped on the day of the disclosure
    found = around(CALENDAR, stock, MARKET, "2022-03-15", span=7)
    assert found["before"] == -7.0 and found["on_the_day"] is None
    assert (found["after"], found["after_traded"]) == (None, 0)


def test_a_window_that_runs_off_the_downloaded_days_gives_no_figure():
    stock = {day: (0.5, 1000) for day in CALENDAR}
    assert around(CALENDAR, stock, MARKET, "2022-03-03", span=7)["before"] is None
    assert around(CALENDAR, stock, MARKET, "2022-03-30", span=7)["after"] is None
    assert around(CALENDAR, stock, MARKET, "2022-04-05", span=7) is None  # after the last downloaded day


def test_a_group_is_summed_up_by_its_middle_and_its_spread():
    assert summary([-10.0, -4.0, -2.0, 1.0, 3.0]) == {"n": 5, "median": -2.0, "q1": -7.0, "q3": 2.0, "share_negative": 0.6}
    assert summary([]) == {"n": 0, "median": None, "q1": None, "q3": None, "share_negative": None}


def test_a_sign_test_says_how_likely_a_split_this_uneven_is_by_chance():
    from riskgraph.domain.price_window import sign_test

    assert sign_test(5, 10) == 1.0
    assert round(sign_test(9, 10), 4) == 0.0215   # 2 * (C(10,9) + C(10,10)) / 2**10
    assert sign_test(0, 0) is None
