import price_fetch


def test_a_day_s_answers_are_kept_as_daily_change_and_volume_per_stock_and_the_two_market_indices():
    stocks = [{"ISU_CD": "215600", "ISU_NM": "신라젠", "MKT_NM": "KOSDAQ", "FLUC_RT": "0.00", "ACC_TRDVOL": "0", "TDD_CLSPRC": "12100"},
              {"ISU_CD": "009410", "ISU_NM": "태영건설", "MKT_NM": "KOSPI", "FLUC_RT": "-1.40", "ACC_TRDVOL": "121415", "TDD_CLSPRC": "10600"}]
    indices = [{"IDX_NM": "코스피 (외국주포함)", "FLUC_RT": ""}, {"IDX_NM": "코스피", "FLUC_RT": "-0.91"}, {"IDX_NM": "코스닥", "FLUC_RT": "-0.20"}]
    assert price_fetch.day_record(stocks, indices) == {
        "index": {"KOSPI": -0.91, "KOSDAQ": -0.2},
        "stocks": {"215600": [0.0, 0, "KOSDAQ"], "009410": [-1.4, 121415, "KOSPI"]}}


def test_a_day_without_an_index_value_is_a_day_the_market_was_closed():
    assert price_fetch.day_record([], [{"IDX_NM": "코스피", "FLUC_RT": ""}]) is None
    assert price_fetch.day_record([], []) is None
