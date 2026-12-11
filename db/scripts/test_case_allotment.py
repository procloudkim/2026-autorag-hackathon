import case_allotment


def test_only_companies_that_first_filed_a_rights_issue_inside_their_window_are_asked_about():
    sets = [{"cut_off": "2023-03-10", "window_start": "2022-03-10", "watch": {"corp_code": "w"},
             "controls": [{"corp_code": "early"}, {"corp_code": "refiled"}, {"corp_code": "inside"}]}]
    filings = {"w": [("2022-06-01", "금전대여결정", "1")],
               "early": [("2022-03-09", "주요사항보고서(유상증자결정)", "2")],
               "refiled": [("2022-06-01", "[기재정정]주요사항보고서(유상증자결정)", "3")],
               "inside": [("2023-03-09", "주요사항보고서(유상증자결정)", "4")]}
    assert case_allotment.with_a_rights_issue(sets, filings) == ["inside"]
