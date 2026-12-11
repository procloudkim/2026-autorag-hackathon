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
