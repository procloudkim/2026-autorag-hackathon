import csv
import json

import bench_eval
from riskgraph.application.analysis import Evidence


def piece(evidence_id, document_id, quote, published_at, company="가나", start=None):
    return Evidence(evidence_id, document_id, "담보계약 보고", published_at, "https://example.test/" + document_id,
                    "본문", quote, {"issuer": company}, "provenance", original_start=start)


LIBRARY = [
    piece("D1-INDEX-TITLE", "D1", "가나/담보계약 보고/2023.07.06", "2023-07-06"),
    piece("D1-e1-aaaaaaaaaaaa-0", "D1", "계약 4건 합계(주식등의 수) 12,7", "2023-07-06", start=0),
    piece("D1-e1-aaaaaaaaaaaa-900", "D1", "91,667 합계(비율) 27.52", "2023-07-06", start=900),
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


def test_validate_reports_a_missing_quote_and_gold_published_after_the_as_of_date():
    missing = item("A1", "2023-08-31", [[{"document_id": "D2", "quote": "합계(주식등의 수) 99"}]])
    leaked = item("A2", "2023-08-17", [[{"document_id": "D2", "quote": "합계(주식등의 수) 13,256,667"}]])
    errors = bench_eval.validate([missing, leaked], LIBRARY)
    assert any(error.startswith("A1") and "quote not found" in error for error in errors)
    assert any(error.startswith("A2") and "after as_of" in error for error in errors)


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
    assert json.dumps(reviewed, ensure_ascii=False)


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
