import xml.etree.ElementTree as ET

import case_figure


def record(kind: str, watch_with: int, control_with: int, kept: bool = False) -> dict:
    return {kind: {"watch_with": watch_with, "watch": 200, "control_with": control_with, "controls": 800, "kept": kept}}


MAIN = {"all": {"sets": 200, "behaviours": record("convertible_bond_issue", 50, 80, True) | record("controlling_shareholder_change", 40, 40, True)
                | record("controlling_stake_pledged", 16, 4, True) | record("lending", 12, 32)}}
ALLOTMENT = {"all": {"behaviours": record("third_party_allotment", 44, 56) | record("other_rights_issue", 14, 36)},
             "one_candidate_is_enough": {"behaviours": record("third_party_allotment", 50, 72) | record("other_rights_issue", 8, 20)}}


def test_rows_give_each_group_s_share_and_a_range_where_the_pairing_rule_changes_it():
    rows = case_figure.rows(MAIN, ALLOTMENT)
    assert [row["label"] for row in rows][:2] == ["전환사채 발행 결정", "최대주주 변경"]
    assert (rows[0]["watch"], rows[0]["control"], rows[0]["note"]) == ((25.0, 25.0), (10.0, 10.0), "통계적으로 유의함 (다중 비교 보정 후)")
    assert rows[3]["note"] == "통계적으로 유의하지 않음"
    assert (rows[4]["watch"], rows[4]["control"]) == ((22.0, 25.0), (7.0, 9.0))  # narrow and wide pairing
    assert [row["primary"] for row in rows] == [True, True, True, True, False, False]


def test_the_figure_is_a_readable_svg_that_prints_every_value_it_draws():
    drawn = case_figure.figure(case_figure.rows(MAIN, ALLOTMENT), sets=200, controls=800)
    root = ET.fromstring(drawn)
    text = " ".join(root.itertext())
    for expected in ("전환사채 발행 결정", "25.0%", "10.0%", "22.0~25.0%", "7.0~9.0%", "대상 기업 (기업이 알린 문제나 거래소가 내린 조치가 있었던 기업)", "비교군 (그때까지 문제나 조치가 없었던 비슷한 기업)", "통계적으로 유의하지 않음"):
        assert expected in text, expected
    assert root.find("{http://www.w3.org/2000/svg}title") is not None and root.find("{http://www.w3.org/2000/svg}desc") is not None
