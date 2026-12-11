from riskgraph.domain import watch_events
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


def test_sets_can_be_narrowed_for_a_sensitivity_check_without_touching_the_fixed_sample():
    from riskgraph.domain.watch_events import narrowed

    sets = [{"cut_off": "2023-03-10", "watch": {"corp_code": "w1"}, "controls": [{"corp_code": "a"}, {"corp_code": "b"}]},
            {"cut_off": "2023-05-02", "watch": {"corp_code": "w2"}, "controls": [{"corp_code": "a"}]},
            {"cut_off": "2023-06-01", "watch": {"corp_code": "w3"}, "controls": [{"corp_code": "b"}]}]
    kept = narrowed(sets, lambda code, one: code not in ("w2", "b"))
    assert [(one["watch"]["corp_code"], [control["corp_code"] for control in one["controls"]]) for one in kept] == [("w1", ["a"])]
    assert len(sets[0]["controls"]) == 2  # the fixed sets are left as they were


def test_a_chooser_answer_outside_the_shortlist_is_no_answer():
    from riskgraph.application.fact_lookup import answer

    entry = {"base_form": "타인에대한채무보증결정", "item_path": "채무보증금액", "row_key": None, "column_name": None}
    catalog = lambda **_: [entry]  # noqa: E731
    facts = lambda **_: [{"document_id": "A", "form": "타인에대한채무보증결정", "base_form": "타인에대한채무보증결정", "value_text": "1"}]  # noqa: E731
    assert answer(catalog, facts, "가나", "채무보증금액은?", "2023-08-31", choose=lambda question, candidates: 7) == []


def test_a_rights_issue_is_retitled_third_party_by_the_method_of_its_latest_version():
    filings = [("2022-03-02", "주요사항보고서(유상증자결정)", "A1"),            # never refiled: found by its own number
               ("2022-05-02", "주요사항보고서(유상증자결정)", "B1"),            # refiled: only the last version has a method
               ("2022-05-20", "[기재정정]주요사항보고서(유상증자결정)", "B2"),
               ("2022-07-01", "유상증자결정(종속회사의주요경영사항)", "S1"),    # a subsidiary's decision is not the company's
               ("2022-08-01", "금전대여결정", "L1"),
               ("2022-09-01", "유상증자결정", "E1")]                            # the exchange's copy: the API never answers for it
    methods = {"A1": "주주배정증자", "B2": "제3자배정증자", "S1": "제3자배정증자"}
    assert watch_events.allotment_titles(filings, methods) == [
        ("2022-03-02", "주요사항보고서(유상증자결정)"), ("2022-05-02", watch_events.THIRD_PARTY_TITLE),
        ("2022-05-20", "[기재정정]주요사항보고서(유상증자결정)"), ("2022-07-01", "유상증자결정(종속회사의주요경영사항)"),
        ("2022-08-01", "금전대여결정"), ("2022-09-01", "유상증자결정")]
    kinds = [watch_events.behaviour_filing(title, rules=watch_events.ALLOTMENT_RULES) for _, title in watch_events.allotment_titles(filings, methods)]
    assert kinds == ["other_rights_issue", "third_party_allotment", None, None, None, None]


def test_when_later_versions_disagree_the_strict_rule_needs_all_of_them_and_the_loose_rule_one():
    filings = [("2022-05-02", "주요사항보고서(유상증자결정)", "B1"), ("2022-06-02", "주요사항보고서(유상증자결정)", "C1"),
               ("2022-06-20", "[기재정정]주요사항보고서(유상증자결정)", "B2"), ("2022-06-21", "[기재정정]주요사항보고서(유상증자결정)", "C2")]
    methods = {"B2": "제3자배정증자", "C2": "일반공모증자"}
    third = lambda found: [day for day, title in found if title == watch_events.THIRD_PARTY_TITLE]  # noqa: E731
    assert third(watch_events.allotment_titles(filings, methods)) == []
    assert third(watch_events.allotment_titles(filings, methods, every_candidate=False)) == ["2022-05-02", "2022-06-02"]
    assert third(watch_events.allotment_titles(filings[:1], {})) == []  # no answer from the API: stays a rights issue of unknown method
