import json
from decimal import Decimal

import fact_build
import fact_eval
import pytest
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


def test_everyday_questions_are_scored_by_the_place_of_the_item_they_mean(tmp_path):
    (tmp_path / "1.zip").write_bytes(zipped(GUARANTEE.format(creditor="농협은행")))
    fact_build.build([row("1", "타인에대한채무보증결정", published_at="2023-08-18")], tmp_path, tmp_path / "facts.duckdb")
    items = fact_eval.catalog(tmp_path / "facts.duckdb")(company="가나", day="2023-08-18")
    asked = [{"company": "가나", "as_of": "2023-08-18", "question": "돈을 빌려준 데는 어디야?", **item} for item in items]
    meant = lambda question, names: [float(name == names[1]) for name in names]  # noqa: E731
    assert len(items) > 1 and fact_eval.everyday(tmp_path / "facts.duckdb", asked[:2], meant) == {"questions": 2, "first": 1, "shown": 2}


def test_missing_previous_value_does_not_match_the_hyphen_in_a_date(tmp_path):
    database = tmp_path / "facts.duckdb"
    first = row("1", "타인에대한채무보증결정", published_at="2023-08-18")
    later = row("2", "[기재정정]타인에대한채무보증결정")
    (tmp_path / "1.zip").write_bytes(zipped(GUARANTEE.replace("채권자", "계약일").format(creditor="2023-07-28")))
    correction = LINKED.replace("채권자", "계약일").replace("농협은행, 경남은행", "-")
    (tmp_path / "2.zip").write_bytes(zipped(correction.format(creditor="2023-08-23")))
    fact_build.build([first, later], tmp_path, database)
    assert fact_eval.links(database) == {"comparable": 1, "agree": 0}


def test_over_time_checks_each_version_under_the_name_on_its_filing(tmp_path):
    (tmp_path / "1.zip").write_bytes(zipped(GUARANTEE.format(creditor="가은행")))
    (tmp_path / "2.zip").write_bytes(zipped(LINKED.replace("가나/", "새이름/").format(creditor="나은행")))
    first = row("1", "타인에대한채무보증결정", published_at="2023-08-18")
    later = row("2", "[기재정정]타인에대한채무보증결정")
    database = tmp_path / "facts.duckdb"
    fact_build.build([{**d, "corp_code": "00123456"} for d in [first, later]], tmp_path, database)
    assert fact_eval.over_time(database) == {"pairs": 1, "before_correct": 1, "after_correct": 1}


def test_set_a_number_questions_are_answered_by_lookup(tmp_path):
    active = fact_build.ROOT / ".scratch/dev03-etl/active.json"
    if not active.is_file():
        pytest.skip("the local snapshot with the pledge reports is not on this machine")
    fact_build.build([], tmp_path, tmp_path / "facts.duckdb", extra=fact_build.pledge_documents(active))
    results = fact_eval.set_a(tmp_path / "facts.duckdb", json.loads(fact_eval.SET_A.read_text(encoding="utf-8")))
    assert [result["id"] for result in results if not result["passed"]] == []
    assert [r["decisions"] for r in results] == [["supported"], ["supported"], ["qualified"], ["supported"]]


def test_a_held_value_is_not_scored_as_an_answer_even_when_the_raw_number_is_right(monkeypatch):
    monkeypatch.setattr(fact_eval, "as_of", lambda *_: [
        {"document_id": "D", "value_number": 10, "decision": "abstain", "check_note": "보고자 미확인"}])
    expected = {"id": "Q", "item": "합계", "expected": 10, "company": "가나", "as_of": "2023-01-01", "flagged": True}
    [score] = fact_eval.set_a(None, [expected])
    assert score["values"] == [10] and not score["passed"]


def test_set_a_never_truncates_a_fraction_into_a_matching_share_count(monkeypatch):
    monkeypatch.setattr(fact_eval, "as_of", lambda *_: [
        {"document_id": "D", "value_number": Decimal("10.25"), "decision": "supported", "check_note": None}])
    expected = {"id": "Q", "item": "합계", "expected": 10, "company": "가나", "as_of": "2023-01-01", "flagged": False}
    [score] = fact_eval.set_a(None, [expected])
    assert not score["passed"] and "10.25" in json.dumps(score)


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
