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
