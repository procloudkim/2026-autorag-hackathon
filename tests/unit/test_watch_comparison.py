from riskgraph.domain.watch_events import behaviour_counts, benjamini_hochberg, comparison, mantel_haenszel


def test_behaviour_filings_are_counted_inside_the_window_with_the_cut_off_day_left_out():
    filings = [("2022-03-09", "금전대여결정"), ("2022-03-10", "금전대여결정"), ("2022-09-01", "[기재정정]금전대여결정"),
               ("2023-03-09", "타인에대한채무보증결정"), ("2023-03-10", "타인에대한채무보증결정"),
               ("2022-12-01", "타인에대한채무보증결정(자회사의 주요경영사항)")]
    assert behaviour_counts(filings, "2022-03-10", "2023-03-10") == {"lending": 1, "debt_guarantee": 1}
    assert behaviour_counts(filings, "2022-03-10", "2023-03-10", include_subsidiary=True)["debt_guarantee"] == 2


def test_the_common_odds_ratio_and_its_test_follow_the_matched_sets():
    # one watch company and two controls per set: (watch with, watch without, controls with, controls without)
    odds_ratio, p_value = mantel_haenszel([(1, 0, 0, 2), (1, 0, 1, 1), (0, 1, 1, 1)])
    assert odds_ratio == 3.0 and abs(p_value - 0.838) < 0.005
    assert mantel_haenszel([(1, 0, 0, 2), (1, 0, 0, 2)])[0] is None        # no control ever had it: the ratio has no bound
    assert mantel_haenszel([(0, 1, 0, 2)]) == (None, None)                  # nobody had it: nothing to test


def test_only_the_p_values_under_the_stepped_line_are_kept():
    assert benjamini_hochberg({"a": 0.01, "b": 0.04, "c": 0.03, "d": 0.5}, 0.05) == {"a"}
    assert benjamini_hochberg({"a": 0.01, "b": 0.02, "c": 0.03, "d": 0.04}, 0.05) == {"a", "b", "c", "d"}
    assert benjamini_hochberg({"a": 0.2, "b": None}, 0.05) == set()


def test_each_behaviour_is_compared_within_its_sets():
    one = {"cut_off": "2023-03-10", "window_start": "2022-03-10", "watch": {"corp_code": "w"},
           "controls": [{"corp_code": "c1"}, {"corp_code": "c2"}]}
    titles = {"w": [("2022-06-01", "금전대여결정"), ("2022-07-01", "금전대여결정")], "c1": [("2022-06-01", "타인에대한채무보증결정")], "c2": []}
    found = comparison([one], titles)
    assert found["lending"] == {"watch_with": 1, "watch": 1, "control_with": 0, "controls": 2, "watch_per_year": 2.0,
                                "control_per_year": 0.0, "odds_ratio": None, "p_value": found["lending"]["p_value"]}
    assert (found["debt_guarantee"]["watch_with"], found["debt_guarantee"]["control_with"]) == (0, 1)
    assert found["capital_reduction"]["watch_with"] == 0 and found["capital_reduction"]["p_value"] is None
