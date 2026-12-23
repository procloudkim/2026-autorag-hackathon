import csv
import json
from dataclasses import replace
from hashlib import sha256

import bench_eval
import numpy as np
import pytest

from riskgraph.application.analysis import Evidence


def piece(evidence_id, document_id, quote, published_at, company="가나", start=None):
    return Evidence(evidence_id, document_id, "담보계약 보고", published_at, "https://example.test/" + document_id,
                    "본문", quote, {"issuer": company}, "provenance", original_start=start)


FIRST = "계약 4건 합계(주식등의 수) 12,7"
LIBRARY = [
    piece("D1-INDEX-TITLE", "D1", "가나/담보계약 보고/2023.07.06", "2023-07-06"),
    piece("D1-e1-aaaaaaaaaaaa-0", "D1", FIRST, "2023-07-06", start=0),
    piece(f"D1-e1-aaaaaaaaaaaa-{len(FIRST)}", "D1", "91,667 합계(비율) 27.52", "2023-07-06", start=len(FIRST)),
    piece("D2-INDEX-TITLE", "D2", "가나/담보계약 보고/2023.08.18", "2023-08-18"),
    piece("D2-e1-bbbbbbbbbbbb-0", "D2", "계약 5건 합계(주식등의 수) 13,256,667", "2023-08-18", start=0),
    piece("X1-e1-cccccccccccc-0", "X1", "다라 공급계약 체결 금액 5억", "2023-08-01", company="다라", start=0),
]


def item(item_id, as_of, gold, company="가나", question="담보로 맡긴 주식은 모두 몇 주인가"):
    return {"id": item_id, "type": "row_vs_total", "company": company, "as_of": as_of, "question": question,
            "answer": "", "gold": gold, "review": {"status": "draft"}}


def test_validate_accepts_a_quote_cut_across_two_windows_of_its_document():
    good = item("A1", "2023-08-17", [[{"document_id": "D1", "quote": "합계(주식등의 수) 12,791,667"}]])
    assert bench_eval.validate([good], LIBRARY) == []


def test_a_page_or_source_change_cannot_complete_a_quote():
    q = item("A1", "2023-08-17", [[{"document_id": "D1", "quote": "합계(주식등의 수) 12,791,667"}]])
    first = replace(LIBRARY[1], source_page=1, original_sha256="a" * 64)
    other_page = replace(LIBRARY[2], source_page=2, original_sha256="a" * 64)
    other_capture = replace(LIBRARY[2], source_page=1, original_sha256="b" * 64)
    for second in (other_page, other_capture):
        assert bench_eval.validate([q], [first, second]) == ["A1: quote not found in D1"]


@pytest.mark.parametrize("start,end", [(-1, None), (0, len(FIRST) + 1)])
def test_invalid_offsets_do_not_prove_adjacency(start, end):
    left = replace(LIBRARY[1], original_start=start, original_end=end)
    right = replace(LIBRARY[2], original_start=start + len(FIRST))
    q = item("A1", "2023-08-17", [[{"document_id": "D1", "quote": "합계(주식등의 수) 12,791,667"}]])
    assert bench_eval.validate([q], [left, right]) == ["A1: quote not found in D1"]


def test_validate_reports_a_missing_quote_and_gold_published_after_the_as_of_date():
    missing = item("A1", "2023-08-31", [[{"document_id": "D2", "quote": "합계(주식등의 수) 99"}]])
    leaked = item("A2", "2023-08-17", [[{"document_id": "D2", "quote": "합계(주식등의 수) 13,256,667"}]])
    errors = bench_eval.validate([missing, leaked], LIBRARY)
    assert any(error.startswith("A1") and "quote not found" in error for error in errors)
    assert any(error.startswith("A2") and "after as_of" in error for error in errors)


def test_validation_uses_the_same_company_and_cutoff_as_retrieval_for_each_piece():
    other = item("Q1", "2023-08-17", [[{"document_id": "X1", "quote": "금액 5억"}]])
    future = item("Q2", "2023-08-17", [[{"document_id": "D1", "quote": "정정값"}]])
    mixed = [*LIBRARY, piece("D1-late", "D1", "정정값", "2023-08-18")]
    errors = bench_eval.validate([other, future], mixed)
    assert len(errors) == 2 and "company" in errors[0] and "after as_of" in errors[1]
    assert bench_eval.validate([dict(other, company=None)], mixed) == []


def test_header_layout_puts_the_document_line_on_every_piece_and_drops_title_only_pieces():
    pieces, headers = bench_eval.corpus(LIBRARY)
    plain, headed = bench_eval.index_texts(pieces, headers, "P"), bench_eval.index_texts(pieces, headers, "H")
    assert plain["D2-INDEX-TITLE"] == "가나/담보계약 보고/2023.08.18"
    assert "D2-INDEX-TITLE" not in headed
    assert headed["D2-e1-bbbbbbbbbbbb-0"].startswith("가나/담보계약 보고/2023.08.18\n계약 5건")


def test_evaluate_never_ranks_a_piece_published_after_the_as_of_date():
    before = item("A1", "2023-08-17", [[{"document_id": "D1", "quote": "계약 4건 합계(주식등의 수)"}]])
    report = bench_eval.evaluate([before], LIBRARY, ks=(2,))
    for row in report["rows"]:
        assert not any(evidence_id.startswith("D2") for evidence_id in row["ranked"]["A1"])
    scoped = next(row for row in report["rows"] if (row["arm"], row["layout"], row["scope"]) == ("bm25_bigram", "P", "company"))
    assert scoped["recall@2"] == 1.0
    assert not any(evidence_id.startswith("X1") for evidence_id in scoped["ranked"]["A1"])


def test_items_without_gold_are_counted_apart_from_the_recall_average():
    abstain = item("A9", "2023-07-01", [])
    report = bench_eval.evaluate([abstain], LIBRARY, ks=(2,))
    assert report["scored_items"] == 0 and report["abstain_items"] == ["A9"]


def test_controls_are_retrieved_even_when_no_conclusion_is_supported():
    yes = item("fact", "2023-08-18", [[{"document_id": "D2", "quote": "13,256,667"}]], question="13,256,667")
    related = item("unconfirmed", "2023-08-18", [], question="담보계약")
    empty = item("early", "2023-07-01", [], question="담보계약")
    report = bench_eval.evaluate([yes, related, empty], LIBRARY)
    assert report["scored_items"] == 1
    for row in report["rows"]:
        assert row["ranked"]["unconfirmed"] and row["ranked"]["early"] == []
        assert row["n"] == 1 and row["recall@10"] == 1.0


def test_vector_input_excludes_future_excerpts_and_keeps_gold_and_id_out_of_the_query():
    question = "수량을 확인할 수 있나요?"
    request = item("do-not-send", "2023-08-17", [], question=question)
    request["answer"] = "private conclusion"
    forbidden = {e.quote for e in LIBRARY if e.published_at > request["as_of"]}

    def embed(texts, query=False):
        if query:
            assert texts == [question]
        else:
            assert not any(quote in text for text in texts for quote in forbidden)
        return np.ones((len(texts), 1))

    report = bench_eval.evaluate([request], LIBRARY, embed=embed)
    dense = [r for r in report["rows"] if r["arm"] == "dense"]
    assert dense and all(r["ranked"]["do-not-send"] and r["recall@10"] is None for r in dense)


def test_neither_a_future_header_nor_a_noneligible_passage_reaches_the_keyword_port(monkeypatch):
    request = item("secret-key", "2023-08-17", [[{"document_id": "D1", "quote": "계약 4건"}]], question="계약 수량")
    library = [*LIBRARY, piece("D1-new-INDEX-TITLE", "D1", "후속 정정", "2023-08-18")]

    def rank(question, texts, pool):
        assert question == "계약 수량" and set(texts) == set(pool)
        assert all("후속 정정" not in text for text in texts.values())
        return pool

    monkeypatch.setattr(bench_eval, "keyword_ranker", lambda: rank)
    bench_eval.evaluate([request], library)


def test_a_duplicate_request_cannot_replace_another_result_with_the_same_id():
    one = item("duplicate", "2023-08-18", [], question="실제 결과는?")
    other = item("duplicate", "2023-07-01", [], question="금액은?")
    with pytest.raises(ValueError, match="duplicate question"):
        bench_eval.evaluate([one, other], LIBRARY)


@pytest.mark.parametrize("broken", ["duplicate", "unknown date", "impossible date"])
def test_unidentifiable_passages_cannot_enter_a_benchmark(broken):
    duplicate = LIBRARY[1]
    extra = duplicate if broken == "duplicate" else replace(
        duplicate, evidence_id="bad", published_at="" if broken == "unknown date" else "2023-02-29")
    with pytest.raises(ValueError):
        bench_eval.evaluate([item("Q", "2023-08-18", [])], [*LIBRARY, extra])


def draft_suite():
    requests = [{"id": f"Q{n}", "company": "가나", "as_of": "2023-08-18", "question": f"{n}번 계약은?"}
                for n in range(30)]
    groups = ["core"] * 18 + ["control"] * 6 + ["insufficient"] * 6
    expected = [{"id": q["id"], "review": "draft", "category": group,
                 "decision": "abstain" if group == "insufficient" else "supported",
                 "needs": [] if group == "insufficient" else [[{"document_id": "D2", "quote": "13,256,667"}]]}
                for q, group in zip(requests, groups, strict=True)]
    return requests, expected


def write_suite(folder, requests, expected):
    manifest = {"snapshot": "original"}
    for name, rows in (("questions", requests), ("expectations", expected)):
        data = "".join(json.dumps(row) + "\n" for row in rows).encode()
        (folder / f"{name}.jsonl").write_bytes(data)
        manifest[f"{name}_sha256"] = sha256(data).hexdigest()
    (folder / "suite.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_suite_joins_separate_questions_and_references_by_id_not_file_order(tmp_path):
    requests, expected = draft_suite()
    write_suite(tmp_path, requests, reversed(expected))
    data = bench_eval.load_suite(tmp_path, "original")
    assert len(data["items"]) == 30
    assert data["items"][0]["gold"] == expected[0]["needs"]
    assert data["items"][-1]["gold"] == []


@pytest.mark.parametrize("broken", ["duplicate", "missing", "mismatch", "short", "leaked", "wrong decision", "empty group"])
def test_suite_rejects_an_incomplete_or_inconsistent_pair_of_files(tmp_path, broken):
    requests, expected = draft_suite()
    if broken == "duplicate":
        expected.append(expected[0])
    if broken == "missing":
        expected.pop()
    if broken == "mismatch":
        requests[0]["id"] = "mismatched"
    if broken == "short":
        expected.pop()
        requests.pop()
    if broken == "leaked":
        requests[0]["gold"] = expected[0]["needs"]
    if broken == "wrong decision":
        expected[-1]["decision"] = "supported"
    if broken == "empty group":
        expected[0]["needs"] = [[]]
    write_suite(tmp_path, requests, expected)
    with pytest.raises(ValueError):
        bench_eval.load_suite(tmp_path, "original")


def test_suite_is_bound_to_the_reviewed_questions_and_snapshot(tmp_path):
    write_suite(tmp_path, *draft_suite())
    with pytest.raises(ValueError, match="snapshot"):
        bench_eval.load_suite(tmp_path, "newer")
    path = tmp_path / "questions.jsonl"
    path.write_bytes(path.read_bytes().replace(b"2023-08-18", b"2023-08-19"))
    with pytest.raises(ValueError, match="questions"):
        bench_eval.load_suite(tmp_path, "original")


@pytest.mark.parametrize("broken", ["date", "rejected", "blank quote", "malformed group", "missing document"])
def test_a_pinned_suite_must_still_have_thirty_executable_requests_and_valid_anchors(tmp_path, broken):
    requests, expected = draft_suite()
    if broken == "date":
        requests[-1]["as_of"] = "2023-02-29"
    if broken == "rejected":
        expected[0]["review"] = "rejected"
    if broken == "blank quote":
        expected[0]["needs"][0][0]["quote"] = "  "
    if broken == "malformed group":
        expected[0]["needs"] = ["invalid"]
    if broken == "missing document":
        expected[0]["needs"][0][0].pop("document_id")
    write_suite(tmp_path, requests, expected)
    with pytest.raises(ValueError):
        bench_eval.load_suite(tmp_path, "original")


def test_review_pool_is_blind_and_limited_to_eligible_question_passage_pairs():
    q = item("reserved", "2023-08-17", [[{"document_id": "D1", "quote": "계약 4건"}]])
    pool = bench_eval.review_pool([q, item("unsigned", "2023-08-18", [])], LIBRARY)
    assert len(pool) == 3
    assert all(set(r) == {"key", "company", "as_of", "question", "published_at", "passage"} for r in pool)
    assert {r["passage"] for r in pool} == {row.quote for row in LIBRARY[:3]}
    assert "reserved" not in json.dumps(pool)


def test_precision_bounds_use_fixed_slots_and_no_point_estimate_until_reviewed():
    q = item("a", "2023-08-17", [[{"document_id": "D1", "quote": "계약 4건"}]], question="계약 합계")
    pool = bench_eval.review_pool([q], LIBRARY)
    judgments = {"version": "v1", "rows": [{"key": p["key"], "group": "계약", "reason": "같은 계약"}
                                             for p in pool if "합계" in p["passage"]]}
    report = bench_eval.evaluate([q], LIBRARY, judgments=judgments)
    base = next(r for r in report["rows"] if (r["arm"], r["scope"], r["layout"]) == ("keyword", "company", "P"))
    assert base["precision@10"] is None
    assert base["precision_counts"] == {"relevant": 1, "unknown": 1, "slots": 10}
    assert base["precision_bounds@10"] == [0.1, 0.2]
    assert report["judgment_version"] == "v1"
    title = next(p for p in pool if "합계" not in p["passage"])
    judgments["rows"].append({"key": title["key"], "group": None, "reason": "제목만 있음"})
    assert bench_eval.evaluate([q], LIBRARY, judgments=judgments)["rows"][0]["precision@10"] == 0.1


@pytest.mark.parametrize("issue", ["duplicate", "foreign", "no reason", "no version", "empty group"])
def test_judgments_must_be_versioned_and_tied_to_one_eligible_passage(issue):
    q = item("a", "2023-08-17", [[{"document_id": "D1", "quote": "계약 4건"}]])
    key = bench_eval.review_pool([q], LIBRARY)[0]["key"]
    row = {"key": "foreign" if issue == "foreign" else key, "group": "" if issue == "empty group" else None,
           "reason": "" if issue == "no reason" else "무관한 제목"}
    data = {"version": "" if issue == "no version" else "v1", "rows": [row, row] if issue == "duplicate" else [row]}
    with pytest.raises(ValueError):
        bench_eval.evaluate([q], LIBRARY, judgments=data)


def test_rejected_items_are_kept_on_record_but_not_scored():
    rejected = item("A1", "2023-08-31", [[{"document_id": "D2", "quote": "합계(주식등의 수) 13,256,667"}]])
    rejected["review"] = {"status": "rejected"}
    report = bench_eval.evaluate([rejected], LIBRARY, ks=(2,))
    assert report["scored_items"] == 0 and report["rejected_items"] == ["A1"]


def test_review_sheet_round_trip_records_the_decision_and_the_correction(tmp_path):
    items = [item("A1", "2023-08-31", [[{"document_id": "D2", "quote": "합계(주식등의 수) 13,256,667"}]])]
    sheet = tmp_path / "sheet.csv"
    bench_eval.write_sheet(items, LIBRARY, sheet)
    rows = list(csv.DictReader(sheet.open(encoding="utf-8-sig")))
    assert rows[0]["근거"].startswith("[D2 2023-08-18]") and rows[0]["원문 링크"] == "https://example.test/D2"
    rows[0].update({"판정": "수정", "고친 질문": "8월 말 기준 담보 주식 합계는?", "메모": "합계 행 확인"})
    with sheet.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    reviewed = bench_eval.accept(items, sheet, reviewer="owner", today="2026-12-11")
    assert reviewed[0]["question"] == "8월 말 기준 담보 주식 합계는?"
    assert reviewed[0]["review"] == {"status": "edited", "by": "owner", "at": "2026-12-11", "note": "합계 행 확인"}


def window(receipt, start, text="가" * 400):
    return piece(f"DART-{receipt}-e0-{'a' * 12}-{start}", f"DART-{receipt}", text, "2023-08-18", start=start)


def test_sample_takes_one_window_per_filing_two_filings_per_company_and_fills_each_form_group():
    rows = [{"receipt_no": str(n), "dart_corp_code": code, "title": title}
            for n, (code, title) in enumerate([("c1", "단일판매ㆍ공급계약체결"), ("c1", "단일판매ㆍ공급계약체결"), ("c1", "단일판매ㆍ공급계약체결"),
                                              ("c2", "타인에대한채무보증결정"), ("c3", "주요사항보고서(유상증자결정)"), ("c4", "기업설명회(IR)개최")])]
    library = [window(n, start) for n in range(6) for start in (0, 900)] + [window(5, 1800, text="짧음")]
    picked = bench_eval.sample_windows(library, rows, lambda code: True, per_group=2)
    documents = [item.document_id for item in picked]
    assert len(documents) == len(set(documents)) == 5
    assert sum(document in ("DART-0", "DART-1", "DART-2") for document in documents) == 2
    assert picked == bench_eval.sample_windows(library, rows, lambda code: True, per_group=2)
    assert bench_eval.sample_windows(library, rows, lambda code: code == "c2", per_group=2)[0].document_id == "DART-3"


def test_draft_check_wants_a_unique_quote_and_a_question_in_its_own_words():
    text = "계약금액(원) 508,926,569,465 최근매출액(원) 1,542,026,244,310 매출액대비(%) 33.00 계약상대 기아자동차"
    document = [window(7, 0, text=text)]
    good = {"question": "이 공급계약 규모는 최근 매출의 몇 퍼센트인가요?", "quote": "매출액대비(%) 33.00"}
    copied = {"question": "계약금액(원) 508,926,569,465 최근매출액(원) 얼마?", "quote": "매출액대비(%) 33.00"}
    absent = {"question": "계약 상대는 누구인가요?", "quote": "현대자동차"}
    assert bench_eval.draft_errors(good, document) == []
    assert bench_eval.draft_errors(copied, document) == ["question copies a four-token run from the passage"]
    assert bench_eval.draft_errors(absent, document) == ["quote must appear exactly once in the filing"]


def test_draft_validation_rejects_a_quote_across_a_gap_and_counts_overlap_once():
    draft = {"question": "몇 주인가요?", "quote": "13,256,667"}
    assert bench_eval.draft_errors(draft, [window(7, 0, "13,"), window(7, 5, "256,667")])
    assert bench_eval.draft_errors(draft, [window(7, 0, "합계 13,256,667"), window(7, 3, "13,256,667")]) == []


def test_questions_that_name_no_company_are_scored_in_the_open_scope_only():
    unnamed = item("C1", "2023-08-31", [[{"document_id": "X1", "quote": "공급계약 체결 금액 5억"}]], company=None,
                   question="공급계약을 체결한 회사의 계약 금액은?")
    report = bench_eval.evaluate([unnamed], LIBRARY, ks=(2,))
    by_scope = {row["scope"]: row for row in report["rows"] if (row["arm"], row["layout"]) == ("bm25_bigram", "P")}
    assert by_scope["company"]["n"] == 0 and by_scope["company"]["recall@2"] is None
    assert by_scope["open"]["n"] == 1 and by_scope["open"]["recall@2"] == 1.0


def test_text_sheet_shows_the_evidence_in_context_and_takes_one_key_decisions(tmp_path):
    items = [item("A1", "2023-08-31", [[{"document_id": "D2", "quote": "합계(주식등의 수) 13,256,667"}]]),
             item("A2", "2023-07-01", [])]
    sheet = tmp_path / "sheet.md"
    bench_eval.write_sheet(items, LIBRARY, sheet)
    text = sheet.read_text(encoding="utf-8")
    assert "## A1 | row_vs_total | 가나 | 기준일 2023-08-31" in text and "원문: https://example.test/D2" in text
    assert "계약 5건 «합계(주식등의 수) 13,256,667»" in text
    filled = text.replace("기각): \n", "기각): ㅇ\n", 1).replace("메모: \n", "메모: 합계 행 확인\n", 1)
    sheet.write_text(filled, encoding="utf-8")
    reviewed = bench_eval.accept(items, sheet, reviewer="owner", today="2026-12-11")
    assert reviewed[0]["review"] == {"status": "verified", "by": "owner", "at": "2026-12-11", "note": "합계 행 확인"}
    assert reviewed[1]["review"] == {"status": "draft"}


def test_an_edit_line_added_by_the_reviewer_replaces_the_question(tmp_path):
    items = [item("A1", "2023-08-31", [[{"document_id": "D2", "quote": "합계(주식등의 수) 13,256,667"}]])]
    sheet = tmp_path / "sheet.md"
    bench_eval.write_sheet(items, LIBRARY, sheet)
    sheet.write_text(sheet.read_text(encoding="utf-8").replace("기각): \n", "기각): ㅅ\n고친 질문: 8월 말 담보 합계는?\n", 1), encoding="utf-8")
    assert bench_eval.accept(items, sheet, "owner", "2026-12-11")[0]["question"] == "8월 말 담보 합계는?"
