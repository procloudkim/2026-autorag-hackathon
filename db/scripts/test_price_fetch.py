import price_fetch


def test_a_day_s_answers_are_kept_as_daily_change_and_volume_per_stock_and_the_two_market_indices():
    stocks = [{"ISU_CD": "900001", "ISU_NM": "가상종목A", "MKT_NM": "KOSDAQ", "FLUC_RT": "0.00", "ACC_TRDVOL": "0", "TDD_CLSPRC": "1000"},
              {"ISU_CD": "900002", "ISU_NM": "가상종목B", "MKT_NM": "KOSPI", "FLUC_RT": "-2.50", "ACC_TRDVOL": "300", "TDD_CLSPRC": "2000"}]
    indices = [{"IDX_NM": "코스피 (외국주포함)", "FLUC_RT": ""}, {"IDX_NM": "코스피", "FLUC_RT": "-0.50"}, {"IDX_NM": "코스닥", "FLUC_RT": "0.30"}]
    assert price_fetch.day_record(stocks, indices) == {
        "index": {"KOSPI": -0.5, "KOSDAQ": 0.3},
        "stocks": {"900001": [0.0, 0, "KOSDAQ"], "900002": [-2.5, 300, "KOSPI"]}}


def test_a_day_without_an_index_value_is_a_day_the_market_was_closed():
    assert price_fetch.day_record([], [{"IDX_NM": "코스피", "FLUC_RT": ""}]) is None
    assert price_fetch.day_record([], []) is None


def test_a_partial_market_response_is_never_saved_as_closed_or_zero_volume():
    import pytest

    indices = [{"IDX_NM": "코스피", "FLUC_RT": "0.0"}, {"IDX_NM": "코스닥", "FLUC_RT": "0.5"}]
    first = {"ISU_CD": "A", "MKT_NM": "KOSPI", "FLUC_RT": "0.0", "ACC_TRDVOL": "10"}
    second = {**first, "ISU_CD": "B", "MKT_NM": "KOSDAQ"}
    for stocks, daily in [
        ([first, second], indices[:1]), ([first], indices), ([first, second], []),
        ([first, second, second], indices), ([first, {**second, "ACC_TRDVOL": ""}], indices),
        ([first, {**second, "FLUC_RT": ""}], indices), ([first, {**second, "FLUC_RT": "nan"}], indices),
    ]:
        with pytest.raises(ValueError):
            price_fetch.day_record(stocks, daily)


def test_an_error_payload_or_another_date_is_not_a_closed_day(monkeypatch):
    from datetime import date
    from unittest.mock import Mock

    import pytest

    connection = Mock()
    monkeypatch.setattr(price_fetch.http.client, "HTTPSConnection", lambda *a, **kw: connection)
    response = connection.getresponse.return_value
    response.status = 200
    response.read.side_effect = [b'{"error":"limit"}', b'{"OutBlock_1":[{"BAS_DD":"20230103"}]}', b'{"OutBlock_1":[]}']
    for _ in range(2):
        with pytest.raises(ValueError):
            price_fetch.ask("dummy", "daily", date(2023, 1, 2))
    assert price_fetch.ask("dummy", "daily", date(2023, 1, 2)) == []


def test_missing_indices_with_stock_trades_must_not_cache_a_holiday(monkeypatch, tmp_path):
    import sys
    from pathlib import Path

    import pytest

    private = tmp_path / ".config/riskgraph"
    private.mkdir(parents=True)
    (private / "krx.key").write_text("dummy")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(price_fetch, "TARGET", tmp_path)
    monkeypatch.setattr(sys, "argv", ["price_fetch", "2023-08-18", "2023-08-18"])

    def fake_ask(key, service, day):
        if service in price_fetch.INDICES:
            return []
        code = "KOSPI" if service == price_fetch.STOCKS[0] else "KOSDAQ"
        return [{"ISU_CD": code, "MKT_NM": code, "FLUC_RT": "0", "ACC_TRDVOL": "1"}]

    monkeypatch.setattr(price_fetch, "ask", fake_ask)
    with pytest.raises(ValueError):
        price_fetch.main()
    assert not (tmp_path / "2023-08-18.json").exists()
