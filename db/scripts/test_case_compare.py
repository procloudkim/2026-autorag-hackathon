import case_compare


def test_a_report_marks_the_primary_hypotheses_and_which_survive_correction():
    one = {"cut_off": "2023-03-10", "window_start": "2022-03-10", "watch": {"corp_code": "w"}, "controls": [{"corp_code": "c"}]}
    sets = [{**one, "watch": {"corp_code": f"w{n}"}, "controls": [{"corp_code": f"c{n}"}]} for n in range(40)]
    by_company = {f"w{n}": [("2022-06-01", "금전대여결정")] for n in range(40)} | {f"c{n}": [] for n in range(40)}
    found = case_compare.report(sets, by_company)
    assert found["sets"] == 40 and found["behaviours"]["lending"]["primary"] and found["behaviours"]["lending"]["kept"]
    assert not found["behaviours"]["debt_guarantee"]["primary"] and not found["behaviours"]["debt_guarantee"]["kept"]
    assert set(case_compare.PRIMARY) <= set(found["behaviours"])


def test_the_allotment_report_counts_third_party_rights_issues_apart_from_the_others():
    sets = [{"cut_off": "2023-03-10", "window_start": "2022-03-10", "watch": {"corp_code": f"w{n}"}, "controls": [{"corp_code": f"c{n}"}]}
            for n in range(40)]
    filings = {f"w{n}": [("2022-06-01", "주요사항보고서(유상증자결정)", f"W{n}")] for n in range(40)} | \
              {f"c{n}": [("2022-06-01", "주요사항보고서(유상증자결정)", f"C{n}")] for n in range(40)}
    methods = {f"w{n}": {f"W{n}": "제3자배정증자"} for n in range(40)} | {f"c{n}": {f"C{n}": "주주배정증자"} for n in range(40)}
    found = case_compare.allotment_report(sets, filings, methods)["behaviours"]
    assert found["third_party_allotment"]["watch_with"] == 40 and found["third_party_allotment"]["control_with"] == 0
    assert found["other_rights_issue"]["watch_with"] == 0 and found["other_rights_issue"]["control_with"] == 40
    assert "lending" not in found


def test_a_report_can_be_run_under_the_second_title_rules():
    from riskgraph.domain.watch_events import RULES_V2
    sets = [{"cut_off": "2023-03-10", "window_start": "2022-03-10", "watch": {"corp_code": "w"}, "controls": [{"corp_code": "c"}]}]
    by_company = {"w": [("2022-06-01", "금전대여결정(대여기간연장)"), ("2022-07-01", "최대주주변경을수반하는주식양수도계약체결")], "c": []}
    first, second = case_compare.report(sets, by_company)["behaviours"], case_compare.report(sets, by_company, rules=RULES_V2)["behaviours"]
    assert (first["lending"]["watch_with"], second["lending"]["watch_with"]) == (1, 0)
    assert second["share_transfer_contract"]["watch_with"] == 1 and "share_transfer_contract" not in first
