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


def test_only_observed_zero_volume_counts_as_a_halt_or_an_entire_week_without_trades():
    day = "2022-03-15"
    zero = {d: (0.0, 0) for d in CALENDAR}
    observed = around(CALENDAR, zero, MARKET, day)
    assert observed["halted_on_the_day"] and observed["no_trading_after"]
    missing = around(CALENDAR, {}, MARKET, day)
    assert not missing["halted_on_the_day"] and not missing["no_trading_after"]
    assert missing["missing_on_the_day"] and missing["missing_after"]
    partial = around(CALENDAR, zero, MARKET, CALENDAR[-1])
    assert partial["incomplete_after"] and not partial["no_trading_after"]
    traded = {d: (1.0, 23) for d in CALENDAR}
    no_index = around(CALENDAR, traded, {}, day)
    assert no_index["missing_on_the_day"] and not no_index["halted_on_the_day"]
    assert no_index["missing_after"] and not no_index["no_trading_after"]
    del zero["2022-03-21"]
    gap = around(CALENDAR, zero, MARKET, day)
    assert gap["missing_after"] and not gap["no_trading_after"]


def test_left_edge_missing_price_and_a_week_of_zeroes_are_distinct_before_disclosure():
    zero = {day: (0.0, 0) for day in CALENDAR}
    assert around(CALENDAR, zero, MARKET, CALENDAR[3])["incomplete_before"]
    assert around(CALENDAR, zero, MARKET, CALENDAR[7])["no_trading_before"]
    gap = around(CALENDAR, {}, MARKET, CALENDAR[7])
    assert gap["missing_before"] and not gap["incomplete_before"] and not gap["no_trading_before"]


def test_partial_zero_volume_and_missing_days_are_traceable_even_in_a_usable_window():
    stock = {day: (1.5, 1) for day in CALENDAR}
    stock["2022-03-10"] = (99, 0)
    del stock["2022-03-11"]
    result = around(CALENDAR, stock, MARKET, "2022-03-15")
    assert result["before"] == 5
    assert result["zero_volume_before"] == result["missing_days_before"] == 1
    assert result["zero_volume_after"] == result["missing_days_after"] == 0
