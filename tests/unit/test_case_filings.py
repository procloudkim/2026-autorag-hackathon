from datetime import date

import pytest

from riskgraph.domain.case_filings import declared_first_day, link_case_filings

RECEIPT = "20230504000001"
DAY = "2023-05-04"
TITLE = "주요사항보고서(유상증자결정)"
CASE = {"document_id": "DART-" + RECEIPT, "company": "이전이름", "corp_code": None, "behavior": "third_party_allotment",
        "published_at": date.fromisoformat(DAY), "decided_on": date.fromisoformat(DAY),
        "measure": None, "value": None, "form": TITLE, "original_ids": None}
SOURCE = {"receipt_no": RECEIPT, "published_at": DAY, "title": TITLE, "company": "현재이름",
          "dart_corp_code": "00123456", "stock_code": "012345"}
HISTORY = {RECEIPT: ("012345", DAY, "rights_issue", TITLE, RECEIPT, "", 0)}


def test_the_disclosure_receipt_links_a_renamed_company_and_preserves_both_classifications():
    linked, = link_case_filings([CASE], [SOURCE], HISTORY)
    assert linked["company"] == "이전이름" and linked["corp_code_from_title"]
    assert (linked["corp_code"], linked["stock_code"]) == ("00123456", "012345")
    assert linked["behavior"] == "third_party_allotment"
    assert linked["publication"]["history_kind"] == "rights_issue"
    assert linked["publication"]["receipt_no"] == RECEIPT and linked["original_status"] == "as_filed"


@pytest.mark.parametrize("change", [
    {"dart_corp_code": "11111111"}, {"stock_code": "543210"}, {"published_at": "2023-05-05"}, {"title": "금전대여결정"},
])
def test_a_conflict_between_the_case_source_and_history_stops_the_join(change):
    with pytest.raises(ValueError, match="mismatch"):
        link_case_filings([{**CASE, "corp_code": "00123456"}], [{**SOURCE, **change}], HISTORY)


def test_duplicate_and_missing_sources_cannot_silently_drop_or_reassign_a_case():
    with pytest.raises(ValueError, match="duplicate"):
        link_case_filings([CASE], [SOURCE, SOURCE], HISTORY)
    with pytest.raises(ValueError, match="missing"):
        link_case_filings([CASE], [], HISTORY)


def corrected_case():
    title = "[기재정정]" + TITLE
    case = {**CASE, "form": title, "published_at": date(2023, 5, 15), "document_id": "DART-20230515000001",
            "original_ids": [CASE["document_id"]]}
    source = {**SOURCE, "title": title, "published_at": "2023-05-15", "receipt_no": "20230515000001"}
    return case, source


def test_a_correction_can_reference_the_unique_original_without_moving_its_publication_day():
    case, source = corrected_case()
    linked, = link_case_filings([case], [source, SOURCE], HISTORY)
    assert linked["publication"]["published_at"] == "2023-05-15"
    assert linked["publication"]["history_kind"] is None
    assert linked["original_status"] == "linked"
    assert linked["original"]["receipt_no"] == RECEIPT
    assert linked["original"]["published_at"] == linked["decided_on"] == DAY


@pytest.mark.parametrize(("titles", "expected"), [
    ([], "unverified"),
    ([SOURCE, {**SOURCE, "receipt_no": "20230504000002"}], "ambiguous"),
    ([{**SOURCE, "stock_code": "000011"}], "unverified"),
    ([{**SOURCE, "dart_corp_code": "00000001"}], "unverified"),
    ([{**SOURCE, "published_at": "2023-05-02"}], "unverified"),
    ([{**SOURCE, "title": "주요사항보고서(전환사채권발행결정)"}], "unverified"),
])
def test_a_family_id_alone_cannot_establish_the_original_filing(titles, expected):
    case, source = corrected_case()
    linked, = link_case_filings([case], [source, *titles], HISTORY)
    assert linked["original_status"] == expected and linked["original"] is None


def test_a_unique_similar_title_is_insufficient_without_a_family_link():
    case, source = corrected_case()
    linked, = link_case_filings([{**case, "original_ids": None}], [source, SOURCE], HISTORY)
    assert linked["original_status"] == "unverified" and linked["original"] is None


@pytest.mark.parametrize(("title", "reason"), [
    ("전환가액의조정", "refixing"),
    ("타인에대한채무보증결정(자회사의 주요경영사항)", "subsidiary"),
    ("주권매매거래정지(중요한 영업정지)", "other_title"),
    ("[기재정정]전환가액의조정", "refiled"),
])
def test_the_reason_a_body_case_is_outside_the_selected_titles_is_preserved(title, reason):
    linked, = link_case_filings([{**CASE, "form": title}], [{**SOURCE, "title": title}], {})
    assert linked["publication"]["history_status"] == reason


def test_two_originals_on_the_declared_day_must_not_link_to_an_older_family_member():
    case, source = corrected_case()
    pair = [{**SOURCE, "receipt_no": receipt, "published_at": "2023-05-08"}
            for receipt in ("20230508000001", "20230508000002")]
    linked, = link_case_filings([{**case, "declared_first_day": "2023-05-08"}], [source, SOURCE, *pair], HISTORY)
    assert linked["original"] is None and linked["original_status"] == "ambiguous"


def test_a_known_first_receipt_vetoes_a_different_filing_on_the_declared_day():
    case, source = corrected_case()
    case.update(declared_first_day=DAY, first_receipt_no="20230504000002", first_published_at="2023-05-05")
    result, = link_case_filings([case], [source, SOURCE], HISTORY)
    assert result["original"] is None and result["original_status"] == "unverified"


def test_a_selector_alone_records_the_receipt_and_date_but_cannot_supply_a_body_or_window():
    case, source = corrected_case()
    case.update(first_receipt_no=RECEIPT, first_published_at=DAY, original_ids=None)
    result, = link_case_filings([case], [source, SOURCE], HISTORY)
    assert result["original"] is None and result["original_status"] == "title_only"
    assert result["first_receipt_no"] == result["candidate_receipt"] == RECEIPT
    assert result["first_published_at"] == DAY


def test_the_declared_first_date_can_identify_a_title_candidate_but_never_changes_the_frozen_case():
    case, source = corrected_case()
    case.update(decided_on=case["published_at"], original_ids=None, declared_first_day=DAY)
    linked, = link_case_filings([case], [source, SOURCE], HISTORY)
    assert linked["decided_on"] == "2023-05-15" and linked["declared_first_day"] == DAY
    assert linked["original_status"] == "title_only" and linked["original"] is None
    assert linked["candidate_receipt"] == RECEIPT


def test_a_date_in_the_body_cannot_point_to_a_filing_after_the_correction():
    case, source = corrected_case()
    with pytest.raises(ValueError, match="date"):
        link_case_filings([{**case, "declared_first_day": "2023-05-16"}], [source, SOURCE], HISTORY)


def test_a_lost_history_row_cannot_be_counted_as_a_title_filter_exclusion():
    with pytest.raises(ValueError, match="missing DART history"):
        link_case_filings([CASE], [SOURCE], {})


def test_a_single_digit_day_does_not_absorb_the_next_section_number():
    assert declared_first_day("2. 정정대상 공시서류의 최초제출일 : 2023. 5. 1 3. 정정사항") == "2023-05-01"
    for header in ["최초제출일 미확인", "정정대상 공시서류의 최초제출일 : 2023년 2월 29일"]:
        with pytest.raises(ValueError, match="first submission date"):
            declared_first_day(header)
