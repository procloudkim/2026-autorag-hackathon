import case_allotment

SETS = [{"cut_off": "2023-03-10", "window_start": "2022-03-10", "watch": {"corp_code": "w"},
         "controls": [{"corp_code": "early"}, {"corp_code": "refiled"}, {"corp_code": "inside"}]}]


def test_only_companies_that_first_filed_a_rights_issue_inside_their_window_are_asked_about():
    filings = {"w": [("2022-06-01", "금전대여결정", "1")],
               "early": [("2022-03-09", "주요사항보고서(유상증자결정)", "2")],
               "refiled": [("2022-06-01", "[기재정정]주요사항보고서(유상증자결정)", "3")],
               "inside": [("2023-03-09", "주요사항보고서(유상증자결정)", "4")]}
    assert case_allotment.with_a_rights_issue(SETS, filings) == ["inside"]


def test_versions_refiled_after_the_collected_titles_end_are_kept_with_the_download():
    listed = [{"rcept_dt": "20240215", "report_nm": "[기재정정]주요사항보고서(유상증자결정)", "rcept_no": "20240215000111"},
              {"rcept_dt": "20240301", "report_nm": "주요사항보고서(전환사채권발행결정)", "rcept_no": "20240301000222"}]
    assert case_allotment.rights_issue_filings(listed) == [["2024-02-15", "[기재정정]주요사항보고서(유상증자결정)", "20240215000111"]]
    answered = [{"rcept_no": "20240215000111", "ic_mthn": "제3자배정증자"}]
    stored = case_allotment.stored(answered, listed)
    assert stored == {"methods": {"20240215000111": "제3자배정증자"},
                      "later_filings": [["2024-02-15", "[기재정정]주요사항보고서(유상증자결정)", "20240215000111"]]}
    filings, methods = case_allotment.with_the_download({"inside": [("2023-03-09", "주요사항보고서(유상증자결정)", "4")]}, {"inside": stored})
    assert filings["inside"][-1] == ("2024-02-15", "[기재정정]주요사항보고서(유상증자결정)", "20240215000111")
    assert methods == {"20240215000111": "제3자배정증자"}


def test_the_method_found_is_checked_against_the_exchange_s_result_filing_that_names_it():
    filings = {"w": [("2022-06-01", "주요사항보고서(유상증자결정)", "W1"),
                     ("2022-08-01", "증권발행결과(자율공시)(제3자배정유상증자)", "W2")],
               "inside": [("2022-06-01", "주요사항보고서(유상증자결정)", "I1"),
                          ("2022-08-01", "증권발행결과(자율공시)(제3자배정유상증자)", "I2")],   # found as another method: disagrees
               "early": [("2022-06-01", "주요사항보고서(유상증자결정)", "E1"),
                         ("2023-06-01", "증권발행결과(자율공시)(주주배정유상증자)", "E2")]}        # too late to be the same issue
    methods = {"W1": "제3자배정증자", "I1": "주주배정증자", "E1": "주주배정증자"}
    assert case_allotment.checked_against_result_filings(SETS, filings, methods) == {"compared": 2, "same": 1}
