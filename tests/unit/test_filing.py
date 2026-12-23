from collections import namedtuple

import pytest

from riskgraph.domain.filing import (
    apply_version,
    base_form,
    corrected_day,
    families,
    is_state_form,
)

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


def major_correction(receipt, published, first):
    form = "주요사항보고서(전환사채권발행결정)"
    return {**filed(receipt, published, first, form), "form": "[기재정정]" + form}


def test_a_declared_first_submission_cannot_follow_an_unrelated_correction_on_that_day():
    prior = major_correction("B", "2022-06-13", "2022-04-08")
    later = major_correction("C", "2022-06-27", "2022-06-13")
    assert families([prior, later]) == {"B": ("B", "2022-04-08"), "C": ("C", "2022-06-13")}


def test_an_ambiguous_correction_cannot_merge_two_originals_or_rewrite_the_past():
    correction = major_correction("C", "2022-06-27", "2022-06-13")
    originals = [filed(key, "2022-06-13", form=correction["base_form"]) for key in ("A", "B")]
    before = families(originals)
    assert families([correction, *originals]) == {**before, "C": ("C", "2022-06-13")}
    assert families([originals[0], correction])["C"] == before["A"]
    assert families([filed("X", "2023-01-01"), filed("Y", "2023-01-01"),
                     filed("Z", "2023-01-02", "2023-01-01")])["Z"] == ("Z", "2023-01-01")


def test_codes_disambiguate_identical_names_and_survive_a_change_of_name():
    correction = {**major_correction("C", "2022-10-13", "2022-03-21"), "corp_code": "00123456"}
    initial = filed("A", "2022-03-21", form=correction["base_form"], company="옛이름")
    original = {**initial, "corp_code": "00123456"}
    other = {**initial, "document_id": "B", "company": correction["company"], "corp_code": "00999999"}
    assert families([original, other, correction]) == {
        "A": ("A", "2022-03-21"), "B": ("B", "2022-03-21"), "C": ("A", "2022-03-21")}


def test_a_future_target_cannot_join_a_family():
    with pytest.raises(ValueError, match="after"):
        families([filed("A", "2022-02-01", "2022-03-01"), filed("B", "2022-03-01")])


def test_missing_original_bodies_cannot_confirm_the_same_major_decision():
    corrections = [major_correction("DART-2", "2022-06-27", "2022-06-13"),
                   major_correction("DART-3", "2022-06-28", "2022-06-13")]
    unrelated = major_correction("DART-1", "2022-06-13", "2022-04-08")
    docs = [{**d, "corp_code": "00123456"} for d in [unrelated, *corrections]]
    title = {"receipt_no": "0", "title": unrelated["base_form"], "dart_corp_code": "00123456", "published_at": "2022-06-13"}
    assert families(docs, [title]) == families(docs) == {
        "DART-1": ("DART-1", "2022-04-08"), "DART-2": ("DART-2", "2022-06-13"), "DART-3": ("DART-3", "2022-06-13")}


def test_the_official_receipt_separates_two_issues_announced_on_the_same_day():
    correction = {**major_correction("DART-3", "2022-06-27", "2022-06-13"),
                  "first_receipt_no": "2", "first_published_at": "2022-06-13"}
    originals = [filed(key, "2022-06-13", form=correction["base_form"]) for key in ("DART-1", "DART-2")]
    assert families([correction, *originals]) == {**families(originals), "DART-3": ("DART-2", "2022-06-13")}
    assert families([originals[0], correction])["DART-3"] == ("DART-3", "2022-06-13")


def test_exchange_correction_naming_a_filing_before_the_selected_original_replaces_neither():
    earlier = filed("DART-1", "2022-01-28")
    selected = filed("DART-2", "2022-03-03")
    correction = {**filed("DART-3", "2022-04-04", "2022-01-28"), "form": "[기재정정]금전대여결정",
                  "first_receipt_no": "2", "first_published_at": "2022-03-03"}
    assert families([earlier, selected, correction]) == {**families([earlier, selected]), "DART-3": (None, None)}
    assert families([selected, correction])["DART-3"] == (None, None)
    follow_up = filed("DART-4", "2022-04-05", "2022-04-04")
    assert families([selected, correction, follow_up])["DART-4"] == (None, None)


def test_only_explicit_receipt_evidence_groups_major_corrections_if_the_body_is_missing():
    a = {**major_correction("DART-2", "2021-03-29", "2021-03-19"), "first_receipt_no": "1", "first_published_at": "2021-03-19"}
    b = {**a, "document_id": "DART-3", "published_at": "2021-03-31"}
    assert families([b, a])["DART-3"] == ("DART-2", "2021-03-19")
    assert families([a, {**b, "first_receipt_no": "4"}])["DART-3"] == ("DART-3", "2021-03-19")


@pytest.mark.parametrize("change", [
    {"corp_code": "00999999"}, {"base_form": "금전대여결정"}, {"published_at": "2021-03-18"},
    {"corrects_day": "2021-03-01"},
])
def test_an_official_receipt_must_still_match_the_company_form_and_publication(change):
    correction = {**major_correction("DART-2", "2021-03-29", "2021-03-19"), "corp_code": "00123456",
                  "first_receipt_no": "1", "first_published_at": "2021-03-19"}
    original = {**filed("DART-1", "2021-03-19", form=correction["base_form"]), "corp_code": correction["corp_code"]}
    with pytest.raises(ValueError, match="first receipt"):
        families([correction, {**original, **change}])


def test_an_attachment_in_the_selector_cannot_substitute_another_original_or_abort_the_build():
    correction = {**major_correction("DART-3", "2022-06-27", "2022-06-13"),
                  "first_receipt_no": "2", "first_published_at": "2022-06-13"}
    issue = filed("DART-1", "2022-06-13", form=correction["base_form"])
    attachment = {**issue, "document_id": "DART-2", "form": "[첨부추가]" + correction["base_form"]}
    result = families([issue, attachment, correction])
    assert len(set(result.values())) == 3


def test_a_receipt_in_the_title_register_cannot_identify_a_different_issuer_when_the_body_is_missing():
    correction = {**major_correction("DART-3", "2022-06-27", "2022-06-13"), "corp_code": "00123456",
                  "first_receipt_no": "2", "first_published_at": "2022-06-14"}
    title = {"receipt_no": "2", "title": correction["base_form"], "dart_corp_code": "00999999", "published_at": "2022-06-14"}
    with pytest.raises(ValueError, match="first receipt"):
        families([correction], [title])


@pytest.mark.parametrize("change", [
    {"first_receipt_no": "20220627000371"}, {"first_receipt_no": "../bad"}, {"first_published_at": "2022-06-28"},
    {"first_published_at": "2022-02-30"}, {"first_published_at": None}, {"receipt_no": "20220627000372"},
])
def test_invalid_or_future_dart_selector_metadata_is_rejected_before_use(change):
    correction = major_correction("DART-20220627000371", "2022-06-27", "2022-06-13")
    reference = {"receipt_no": "20220627000371", "title": correction["form"], "published_at": correction["published_at"],
                 "dart_corp_code": "00123456", "first_receipt_no": "20220613000210", "first_published_at": "2022-06-13"}
    with pytest.raises(ValueError, match="DART"):
        apply_version(correction, {"20220627000371": {**reference, **change}})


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
