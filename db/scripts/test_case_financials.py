import case_financials


def test_total_assets_prefer_the_consolidated_statement_and_ignore_other_accounts():
    rows = [{"corp_code": "1", "account_nm": "자산총계", "fs_div": "OFS", "thstrm_amount": "1,000"},
            {"corp_code": "1", "account_nm": "자산총계", "fs_div": "CFS", "thstrm_amount": "2,500"},
            {"corp_code": "1", "account_nm": "부채총계", "fs_div": "CFS", "thstrm_amount": "900"},
            {"corp_code": "2", "account_nm": "자산총계", "fs_div": "OFS", "thstrm_amount": "700"},
            {"corp_code": "3", "account_nm": "자산총계", "fs_div": "OFS", "thstrm_amount": "-"}]
    assert case_financials.total_assets(rows) == {"1": 2500, "2": 700}


def test_companies_are_asked_for_a_hundred_at_a_time():
    assert [len(batch) for batch in case_financials.batches([str(n) for n in range(250)])] == [100, 100, 50]


def test_a_refused_call_stops_the_download_instead_of_passing_for_unknown_size():
    import pytest

    assert case_financials.rows_of({"status": "000", "list": [{"corp_code": "1"}]}) == [{"corp_code": "1"}]
    assert case_financials.rows_of({"status": "013", "message": "조회된 데이타가 없습니다."}) == []
    with pytest.raises(RuntimeError, match="020"):
        case_financials.rows_of({"status": "020", "message": "요청 제한을 초과하였습니다."})
