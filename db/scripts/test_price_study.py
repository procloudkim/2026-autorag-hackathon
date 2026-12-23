import price_study


def test_disclosures_that_follow_another_within_the_window_are_left_out():
    days = [(10, "2022-01-14", "a"), (12, "2022-01-18", "b"), (17, "2022-01-25", "c"), (30, "2022-02-14", "d"), (37, "2022-02-23", "e")]
    assert [kind for _, _, kind in price_study.first_of_each_run(days, 7)] == ["a", "d"]
