import case_compare


def test_a_report_marks_the_primary_hypotheses_and_which_survive_correction():
    one = {"cut_off": "2023-03-10", "window_start": "2022-03-10", "watch": {"corp_code": "w"}, "controls": [{"corp_code": "c"}]}
    sets = [{**one, "watch": {"corp_code": f"w{n}"}, "controls": [{"corp_code": f"c{n}"}]} for n in range(40)]
    by_company = {f"w{n}": [("2022-06-01", "금전대여결정")] for n in range(40)} | {f"c{n}": [] for n in range(40)}
    found = case_compare.report(sets, by_company)
    assert found["sets"] == 40 and found["behaviours"]["lending"]["primary"] and found["behaviours"]["lending"]["kept"]
    assert not found["behaviours"]["debt_guarantee"]["primary"] and not found["behaviours"]["debt_guarantee"]["kept"]
    assert set(case_compare.PRIMARY) <= set(found["behaviours"])
