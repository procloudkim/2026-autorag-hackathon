import json

import pytest

import fact_build
import fact_eval
from test_fact_build import GUARANTEE, LINKED, row, zipped


def test_generated_questions_and_corrections_are_scored_from_the_database(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "1.zip").write_bytes(zipped(GUARANTEE.format(creditor="농협은행, 경남은행")))
    (raw / "2.zip").write_bytes(zipped(LINKED.format(creditor="농협은행, 국민은행")))
    rows = [row("1", "타인에대한채무보증결정", published_at="2023-08-18"), row("2", "[기재정정]타인에대한채무보증결정")]
    fact_build.build(rows, raw, tmp_path / "facts.duckdb")
    scored = fact_eval.generated(tmp_path / "facts.duckdb", 3)
    assert scored["questions"] == 3 and scored["top3"] == 3 and scored["unanswered"] == 0
    assert fact_eval.over_time(tmp_path / "facts.duckdb") == {"pairs": 1, "before_correct": 1, "after_correct": 1}
    assert fact_eval.links(tmp_path / "facts.duckdb") == {"comparable": 1, "agree": 1}


def test_set_a_number_questions_are_answered_by_lookup(tmp_path):
    active = fact_build.ROOT / ".scratch/dev03-etl/active.json"
    if not active.is_file():
        pytest.skip("the local snapshot with the pledge reports is not on this machine")
    fact_build.build([], tmp_path, tmp_path / "facts.duckdb", extra=fact_build.pledge_documents(active))
    results = fact_eval.set_a(tmp_path / "facts.duckdb", json.loads(fact_eval.SET_A.read_text(encoding="utf-8")))
    assert [result["id"] for result in results if not result["passed"]] == []


def test_title_judgement_is_checked_against_what_the_body_gave(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "1.zip").write_bytes(zipped(GUARANTEE.format(creditor="가은행")))
    (raw / "2.zip").write_bytes(zipped(GUARANTEE.replace("자기자본대비(%)", "비고").format(creditor="나은행")))  # no size item in the body
    (raw / "3.zip").write_bytes(zipped(GUARANTEE.format(creditor="다은행")))
    rows = [row("1", "타인에대한채무보증결정", published_at="2023-08-01"), row("2", "타인에대한채무보증결정", published_at="2023-08-02"),
            row("3", "단일판매ㆍ공급계약체결", published_at="2023-08-03")]
    fact_build.build(rows, raw, tmp_path / "facts.duckdb")
    assert fact_eval.title_agreement(tmp_path / "facts.duckdb") == {"debt_guarantee": {"titles": 2, "with_case": 1}}
