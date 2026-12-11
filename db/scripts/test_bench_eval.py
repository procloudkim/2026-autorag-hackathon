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
