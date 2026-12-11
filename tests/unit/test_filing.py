from collections import namedtuple

from riskgraph.domain.filing import base_form, corrected_day, families, is_state_form

Dated = namedtuple("Dated", "path day")


def filed(document_id, published_at, corrects_day=None, form="금전대여결정", company="가나"):
    return {"document_id": document_id, "company": company, "base_form": form, "published_at": published_at, "corrects_day": corrects_day}


def test_a_correction_shares_its_form_name_with_the_original():
    assert base_form("[기재정정]금전대여결정") == "금전대여결정"
    assert is_state_form("[기재정정]주식등의대량보유상황보고서(일반)") and not is_state_form("금전대여결정")


def test_a_chain_of_corrections_is_one_family_dated_by_its_first_version():
    chain = [filed("A", "2021-08-19"), filed("B", "2022-08-19", "2021-08-19"), filed("C", "2023-08-18", "2022-08-19")]
    assert families(chain) == {"A": ("A", "2021-08-19"), "B": ("A", "2021-08-19"), "C": ("A", "2021-08-19")}


def test_corrections_of_an_unloaded_original_still_belong_together():
    found = families([filed("B", "2022-08-19", "2021-08-19"), filed("C", "2023-08-18", "2021-08-19")])
    assert found["B"] == found["C"] == ("B", "2021-08-19")


def test_separate_filings_stay_separate():
    found = families([filed("A", "2023-08-18"), filed("B", "2023-08-18"), filed("C", "2023-08-20", form="타인에대한채무보증결정"),
                      filed("D", "2023-08-21", "2023-08-20", company="다라")])
    assert len({family for family, _ in found.values()}) == 4


def test_the_corrected_day_comes_from_the_named_item_or_the_restated_cover():
    named = [Dated(("2. 정정관련 공시서류제출일",), "2023-04-10"), Dated(("금융위원회 귀중",), "2023-01-01")]
    cover = [Dated(("금융위원회 / 한국거래소 귀중",), "2023-08-16")]
    assert corrected_day(named, "[기재정정]금전대여결정", "2023-08-18") == "2023-04-10"
    assert corrected_day(cover, "[기재정정]주요사항보고서(유상증자결정)", "2023-08-18") == "2023-08-16"
    assert corrected_day(cover, "주요사항보고서(유상증자결정)", "2023-08-18") is None
    assert corrected_day(cover, "[기재정정]주요사항보고서(유상증자결정)", "2023-08-16") is None
