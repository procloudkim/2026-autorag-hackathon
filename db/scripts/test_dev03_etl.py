from pathlib import Path

import pytest

from dev03_etl import Capture, extract, parse_day, source_registry


ROOT = Path(__file__).resolve().parents[2]


def test_publication_date_normalization_rejects_impossible_date():
    assert parse_day("2019년 3월 19일") == "2019-03-19"
    assert parse_day("2023.06.16") == "2023-06-16"
    with pytest.raises(ValueError):
        parse_day("2023.02.30")


def test_relation_disappears_if_raw_condition_is_missing():
    text = ("금융위원회 / 한국거래소 귀중 2019년 3월 19일 회 사 명 : 새이름(주) 대 표 이 사 : 담당자 "
            "전환사채권 발행결정 1. 사채의 종류 회차 30 5. 사채만기일 "
            "Pexastimogene devacirepvec(펙사벡)의 무용성 평가 무용성 평가가 부정적일 경우 "
            "연복리 6.0%로 상향조정된다. 무용성 평가가 긍정적일 경우 조정되지 않는다. 라. 자금사용목적")
    source = Capture("unregistered-capture", "https://kind.krx.co.kr/external/2099/01/01/000001/20990101000001/11324.htm", "a" * 64, "")
    parsed = extract([source], {source.source_id: {0: text}})
    assert {row["name"] for row in parsed["entity"]} >= {"새이름", "새이름 제30회 전환사채"}
    assert "YIELD_CONDITIONED_ON" in {row["kind"] for row in parsed["relation"]}
    without_condition = text.replace("연복리 6.0%로 상향조정된다.", "별도 내용.")
    parsed = extract([source], {source.source_id: {0: without_condition}})
    assert "YIELD_CONDITIONED_ON" not in {row["kind"] for row in parsed["relation"]}


def test_source_registry_contains_no_entity_or_relation_annotations():
    rows = source_registry()
    assert len(rows) >= 1
    assert not any("relations" in row or "entities" in row or "published_at" in row for row in rows)


def test_optional_unsupported_document_does_not_drop_supported_filing():
    from dev03_etl import extract_additional

    text = ("새회사/증권 발행결과(자율공시)/(2024.11.07) 증권 발행결과 "
            "1. 증권의 종류 제12회 사모 전환사채 3. 발행내역 실제발행금액(원) 1,000 "
            "납입일 2024-11-06 4. 상장예정 여부")
    unsupported = Capture("unparsed", "https://dart.fss.or.kr/report/viewer.do?rcpNo=20241107000002", "b" * 64, "other.html")
    novel = Capture("new-capture", "https://dart.fss.or.kr/report/viewer.do?rcpNo=20241107000001", "a" * 64, "new.html")
    records = extract([], {})
    outcomes = extract_additional(records, [unsupported, novel], {
        "unparsed": {0: "분기보고서 기타 투자정보"},
        "new-capture": {0: text},
    })
    assert [result["status"] for result in outcomes] == ["unsupported", "parsed"]
    assert [row["document_id"] for row in records["document"]] == ["DART-20241107000001"]
    assert records["relation"][0]["kind"] == "REPORTED_BOND_SETTLEMENT"
    assert records["event"][0]["event_date"] == "2024-11-06"
    assert records["document"][0]["published_at"] == "2024-11-07"


def test_dart_role_flip_changes_semantic_output_with_renamed_capture_ids():
    from dev03_evidence import plain_text

    rows = [row for row in source_registry() if "dart.fss.or.kr" in row["url"]]
    captures = [Capture(**(row | {"source_id": f"opaque-{index}"})) for index, row in enumerate(rows)]
    if not all((ROOT / "corpus/dev03" / item.file).is_file() for item in captures):
        pytest.skip("local official DART captures are not distributed")
    pages = {item.source_id: {0: plain_text((ROOT / "corpus/dev03" / item.file).read_bytes(), None)} for item in captures}
    baseline = extract(captures, pages)
    cover = next(item.source_id for item in captures if "eleId=1&" in item.url)
    pages[cover][0] = pages[cover][0].replace("발행회사와의 관계 최대주주", "발행회사와의 관계 해당 없음")
    changed = extract(captures, pages)
    assert {row["kind"] for row in baseline["relation"]} == {"HAS_MAJOR_SHAREHOLDER", "PLEDGES_SHARES"}
    assert {row["kind"] for row in changed["relation"]} == {"PLEDGES_SHARES"}


@pytest.mark.parametrize(
    "heading, body, kinds, counterparty",
    [
        (
            "타인에대한채무보증결정",
            "타인에 대한 채무보증 결정 1. 채무자 (주)다른개발 - 회사와의 관계 - "
            "2. 채권자 (주)다른은행 3. 채무(차입)금액(원) 500 "
            "4. 채무보증내역 채무보증금액(원) 500 5. 채무보증 총 잔액(원) 500 "
            "6. 이사회결의일(결정일) 2024-11-06 7. 기타 사항",
            {"ANNOUNCED_DEBT_GUARANTEE", "NAMED_GUARANTEE_CREDITOR"},
            "다른개발",
        ),
        (
            "금전대여 결정",
            "금전대여 결정 1. 대여 상대 (주)다른개발 영문 Other - 회사와의 관계 계열회사 "
            "2. 금전대여 내역 거래일자 2024-11-08 대여금액(원) 500 "
            "3. 금전대여 목적 사업비 4. 금전대여 총잔액(원) 500 "
            "5. 이사회결의일(결정일) 2024-11-06 6. 기타 사항",
            {"ANNOUNCED_LOAN_DECISION", "NAMES_LOAN_BORROWER"},
            "다른개발",
        ),
    ],
)
def test_additional_financial_decision_parser_uses_original_roles(heading, body, kinds, counterparty, tmp_path):
    guarantee = "채무보증" in heading
    fields = (
        [("1. 채무자", "(주)다른개발"), ("2. 채권자", "(주)다른은행"),
         ("채무보증금액(원)", "500"), ("6. 이사회결의일(결정일)", "2024-11-06")]
        if guarantee else
        [("1. 대여 상대", "(주)다른개발"), ("대여금액(원)", "500"),
         ("5. 이사회결의일(결정일)", "2024-11-06")]
    )
    html = tmp_path / "a.html"
    html.write_text("<table>" + "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k,v in fields) + "</table>")
    source = Capture("new", "https://dart.fss.or.kr/report/viewer.do?rcpNo=20241107000001", "a" * 64, "a.html")
    records = extract([source], {"new": {0: f"새회사/{heading}/(2024.11.07){body}"}}, {"new": html})
    assert {row["kind"] for row in records["relation"]} == kinds
    assert counterparty in {row["name"] for row in records["entity"]}
    assert records["document"][0]["published_at"] == "2024-11-07"
    assert records["event"][0]["event_date"] == "2024-11-06"


def test_text_outside_a_table_cannot_create_a_financial_edge():
    source = Capture("plain", "https://dart.fss.or.kr/report/viewer.do?rcpNo=20241107000001", "a" * 64, "plain.html")
    text = ("새회사/금전대여 결정/(2024.11.07)금전대여 결정 "
            "1. 대여 상대 다른개발 영문 Other - 회사와의 관계 계열회사 "
            "2. 금전대여 내역 거래일자 2024-11-08 대여금액(원) 500 "
            "3. 금전대여 목적 사업비 4. 금전대여 총잔액(원) 500 "
            "5. 이사회결의일(결정일) 2024-11-06 6. 기타 사항")
    with pytest.raises(ValueError, match="HTML table"):
        extract([source], {"plain": {0: text}})
