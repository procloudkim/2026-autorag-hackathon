import io
import zipfile

import bench_corpus
import bench_eval


def row(receipt, title, company="현재이름", published_at="2023-08-18"):
    return {"receipt_no": receipt, "title": title, "company": company, "published_at": published_at}


def zipped(body: bytes, name="doc.xml") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(name, body)
    return buffer.getvalue()


EXCHANGE = ("<html><head><style>.x{color:red}</style></head><body>덕양산업/단일판매ㆍ공급계약체결/(2023.08.18)단일판매ㆍ공급계약체결"
            "<table><tr><td>계약금액(원)</td><td>508,926,569,465</td></tr></table></body></html>").encode("cp949")
REPORT = ('<?xml version="1.0" encoding="utf-8"?><DOCUMENT><DOCUMENT-NAME>주요사항보고서</DOCUMENT-NAME>'
          "<COMPANY-NAME>씨비아이(주)</COMPANY-NAME><BODY><P>권면총액 10,000,000,000</P></BODY></DOCUMENT>").encode("utf-8")


def test_ownership_forms_with_personal_details_are_left_out():
    rows = [row("1", "타인에대한채무보증결정"), row("2", "[기재정정]주식등의대량보유상황보고서(일반)"),
            row("3", "임원ㆍ주요주주특정증권등소유상황보고서"), row("4", "최대주주등소유주식변동신고서")]
    assert [item["receipt_no"] for item in bench_corpus.selected(rows)] == ["1"]


def test_saved_dart_versions_distinguish_two_issues_and_the_day_the_first_filing_went_public():
    versions = bench_corpus.filing_versions()
    assert versions["20220623000432"]["first_receipt_no"] == "20220613000205"
    assert versions["20220627000371"]["first_receipt_no"] == "20220613000210"
    assert versions["20171024900508"]["dart_corp_code"] == versions["20230828900332"]["dart_corp_code"] == "00130383"
    first = versions["20230823000431"]
    assert (first["first_receipt_no"], first["first_published_at"]) == ("20230622000511", "2023-06-23")


def test_body_text_reads_both_encodings_and_the_company_name_written_in_the_filing():
    text, company = bench_corpus.body_text(zipped(EXCHANGE))
    assert company == "덕양산업" and "color" not in text and text.endswith("계약금액(원) 508,926,569,465")
    text, company = bench_corpus.body_text(zipped(REPORT))
    assert company == "씨비아이(주)" and "권면총액 10,000,000,000" in text


def test_pieces_keep_exact_offsets_and_carry_the_name_used_at_filing_time():
    library = bench_corpus.pieces(row("20230818800218", "단일판매ㆍ공급계약체결", company="디와이덕양"), zipped(EXCHANGE), size=20)
    title, windows = library[0], library[1:]
    assert title.evidence_id == "DART-20230818800218-INDEX-TITLE" and title.quote == "덕양산업/단일판매ㆍ공급계약체결/2023.08.18"
    assert all(bench_eval.WINDOW.match(item.evidence_id) for item in windows)
    assert [item.original_start for item in windows] == list(range(0, 20 * len(windows), 20))
    assert "".join(item.quote for item in windows) == bench_corpus.body_text(zipped(EXCHANGE))[0]
    assert {item.published_at for item in library} == {"2023-08-18"} and windows[0].entities == {"issuer": "덕양산업"}


def test_fetch_skips_saved_files_records_refusals_and_stops_at_the_daily_limit(tmp_path):
    (tmp_path / "1.zip").write_bytes(zipped(REPORT))
    calls = []

    def get(receipt):
        calls.append(receipt)
        return {"2": zipped(EXCHANGE), "3": b"<result><status>014</status></result>",
                "4": b"<result><status>020</status></result>"}[receipt]

    manifest = bench_corpus.fetch([row(str(n), "공시") for n in range(1, 6)], tmp_path, get, pause=0)
    assert calls == ["2", "3", "4"]
    assert manifest["2"]["status"] == "ok" and len(manifest["2"]["sha256"]) == 64 and (tmp_path / "2.zip").is_file()
    assert manifest["3"]["status"] == "014" and manifest["4"]["status"] == "020" and "5" not in manifest
