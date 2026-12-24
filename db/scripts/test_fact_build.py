import io
import zipfile

import duckdb
import fact_build
import pytest


def zipped(body: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("doc.xml", body.encode("cp949"))
    return buffer.getvalue()


def row(receipt, title, company="현재이름", published_at="2023-08-23"):
    return {"receipt_no": receipt, "title": title, "company": company, "published_at": published_at}


GUARANTEE = """<html><body>가나/타인에대한채무보증결정/(2023.08.18)타인에대한채무보증결정
<table>
<tr><td colspan="3">2. 채권자</td><td colspan="2">{creditor}</td></tr>
<tr><td rowspan="2">4. 채무보증내역</td><td colspan="2">채무보증금액(원)</td><td colspan="2">360,000,000,000</td></tr>
<tr><td colspan="2">자기자본대비(%)</td><td colspan="2">51.65</td></tr>
</table></body></html>"""
CORRECTION = """<html><body>가나/타인에대한채무보증결정/(2023.08.23)타인에대한채무보증결정
<table><tr><td>정정항목</td><td>정정전</td><td>정정후</td></tr>
<tr><td>2. 채권자</td><td>농협은행, 경남은행</td><td>농협은행, 국민은행</td></tr></table>""" + GUARANTEE.split("결정\n", 1)[1]


def test_tables_keep_row_and_column_spans():
    table = fact_build.tables(zipped(GUARANTEE.format(creditor="농협은행")))[0]
    assert table[0] == [("2. 채권자", 1, 3), ("농협은행", 1, 2)]
    assert table[1][0] == ("4. 채무보증내역", 2, 1)


def test_a_document_becomes_typed_facts_with_the_company_name_of_its_day():
    result = fact_build.document(row("1", "타인에대한채무보증결정"), zipped(GUARANTEE.format(creditor="농협은행")))
    assert result["company"] == "가나" and result["failures"] == [] and result["unread_rows"] == 0
    amount = next(fact for fact in result["facts"] if fact.path[-1] == "채무보증금액(원)")
    assert str(amount.number) == "360000000000" and amount.unit == "원"


def test_a_correction_whose_new_value_is_missing_from_the_corrected_form_is_flagged():
    agreed = fact_build.document(row("2", "[기재정정]타인에대한채무보증결정"), zipped(CORRECTION.format(creditor="농협은행, 국민은행")))
    differs = fact_build.document(row("3", "[기재정정]타인에대한채무보증결정"), zipped(CORRECTION.format(creditor="농협은행, 경남은행")))
    assert agreed["failures"] == []
    assert differs["failures"] == [("correction", "2. 채권자", "2. 채권자: 정정후 '농협은행, 국민은행', 본문 '농협은행, 경남은행'")]


def test_build_stores_documents_facts_and_failures_and_reports_coverage(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "1.zip").write_bytes(zipped(GUARANTEE.format(creditor="농협은행")))
    (raw / "3.zip").write_bytes(zipped(CORRECTION.format(creditor="농협은행, 경남은행")))
    rows = [row("1", "타인에대한채무보증결정", published_at="2023-08-18"), row("3", "[기재정정]타인에대한채무보증결정"), row("9", "없는 문서")]
    report = fact_build.build(rows, raw, tmp_path / "facts.duckdb")
    assert (report["documents"], report["missing"], report["failures"]) == (2, 1, {"correction": 1})
    assert report["facts"] == 8 and report["numeric_facts"] == 4 and report["row_coverage"] == 1.0
    with duckdb.connect(str(tmp_path / "facts.duckdb"), read_only=True) as database:
        assert database.table("rg_fact.fact").count("*").fetchall()[0][0] == 8
        assert database.table("rg_fact.check_failure").fetchall() == [("DART-3", "correction", "2. 채권자", "2. 채권자: 정정후 '농협은행, 국민은행', 본문 '농협은행, 경남은행'")]
        stored = database.table("rg_fact.document").filter("document_id = 'DART-1'").fetchall()[0]
    assert stored[1:6] == ("가나", "타인에대한채무보증결정", "타인에대한채무보증결정", __import__("datetime").date(2023, 8, 18), None)


def test_review_sample_is_seeded_and_always_contains_the_failures(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "1.zip").write_bytes(zipped(GUARANTEE.format(creditor="농협은행")))
    (raw / "3.zip").write_bytes(zipped(CORRECTION.format(creditor="농협은행, 경남은행")))
    rows = [row("1", "타인에대한채무보증결정"), row("3", "[기재정정]타인에대한채무보증결정")]
    first, second = tmp_path / "a.md", tmp_path / "b.md"
    fact_build.write_review(rows, raw, first, sample=2)
    fact_build.write_review(rows, raw, second, sample=2)
    text = first.read_text(encoding="utf-8")
    assert text == second.read_text(encoding="utf-8")
    assert text.count("## F") == 2 and "## X1 | 검사 실패 | correction" in text and "판정(ㅇ 맞음 / ㄱ 틀림): " in text


def test_a_correction_passes_when_only_the_notation_differs_or_the_new_text_is_part_of_the_item():
    from riskgraph.domain.table_facts import Fact, typed

    def stated(label, text):
        return Fact(1, 0, (label,), None, None, text, *typed(text, label))

    def corrected(label, text):
        return Fact(0, 1, ("정정사항",), label, "정정후", text, *typed(text, label))

    same_day = [corrected("5. 예정일자", "2023년 8월 22일"), stated("5. 예정일자", "2023-08-22")]
    part = [corrected("7. 지급", "잔금 : 2023.09.20"), stated("7. 지급", "1) 현금 지급 2) 잔금 : 2023.09.20")]
    other_day = [corrected("5. 예정일자", "2023년 8월 22일"), stated("5. 예정일자", "2023-08-23")]
    from riskgraph.domain.table_facts import correction_failures

    assert correction_failures(same_day) == [] and correction_failures(part) == []
    assert correction_failures(other_day) == [("5. 예정일자", "5. 예정일자: 정정후 '2023년 8월 22일', 본문 '2023-08-23'")]


LINKED = CORRECTION.replace("<table><tr><td>정정항목", "<table><tr><td>2. 정정관련 공시서류제출일</td><td>2023-08-18</td></tr></table>\n<table><tr><td>정정항목")


def cases_on(database, day):
    from riskgraph.adapters.fact_store import behavior_cases

    return behavior_cases(database)(day=day)


def lookup(database):
    from riskgraph.adapters.fact_store import standing_facts
    from riskgraph.application.fact_lookup import as_of

    return lambda company, item, day: as_of(standing_facts(database), company, item, day)


def test_first_submission_in_the_body_dates_the_decision_but_never_backdates_the_correction(tmp_path):
    from riskgraph.adapters.fact_store import reader

    title = "주요사항보고서(전환사채권발행결정)"
    (tmp_path / "1.zip").write_bytes(zipped("""
        <p>2. 정정대상 공시서류의 최초제출일 : 2021년 03월 19일</p>
        <table><tr><td>금융위원회 / 한국거래소 귀중</td><td>2021년 03월 29일</td></tr></table>
        <table><tr><td>2. 사채의 권면총액(원)</td><td>10,000</td></tr></table>
    """))
    db = tmp_path / "facts.duckdb"
    fact_build.build([row("1", "[기재정정]" + title, published_at="2021-03-29")], tmp_path, db)
    query = reader(db, "fact_case_publications")
    assert query(day="2021-03-28") == []
    case, = query(day="2021-03-29")
    assert str(case["decided_on"]) == "2021-03-19"
    assert str(case["published_at"]) == "2021-03-29" and case["value"] == 10000
    assert case["original_ids"] is None


@pytest.mark.parametrize("first", ["2021-03-30", "2021-02-29", "2021-03-19 정정대상 공시서류의 최초제출일 : 2021-03-20"])
def test_an_invalid_or_conflicting_first_submission_cannot_replace_a_saved_build(tmp_path, first):
    database = tmp_path / "facts.duckdb"
    database.write_bytes(b"previous")
    (tmp_path / "1.zip").write_bytes(zipped(f"<p>정정대상 공시서류의 최초제출일 : {first}</p>"))
    correction = row("1", "[기재정정]주요사항보고서(유상증자결정)", published_at="2021-03-29")
    with pytest.raises(ValueError, match="first submission date"):
        fact_build.build([correction], tmp_path, database)
    assert database.read_bytes() == b"previous"


@pytest.mark.parametrize("form", ["공개매수신고서", "공개매수설명서"])
def test_tender_offer_corrections_also_name_the_first_filing(form):
    correction = row("1", "[기재정정]" + form, published_at="2021-10-08")
    source = zipped("<p>2. 정정대상 공시서류의 최초제출일 : 2021년 09월 08일</p>")
    assert fact_build.document(correction, source)["corrects_day"] == "2021-09-08"


def test_a_correction_replaces_its_original_from_the_day_it_is_published(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "1.zip").write_bytes(zipped(GUARANTEE.format(creditor="농협은행, 경남은행")))
    (raw / "2.zip").write_bytes(zipped(LINKED.format(creditor="농협은행, 국민은행")))
    rows = [row("1", "타인에대한채무보증결정", published_at="2023-08-18"), row("2", "[기재정정]타인에대한채무보증결정")]
    fact_build.build(rows, raw, tmp_path / "facts.duckdb")
    creditor = lookup(tmp_path / "facts.duckdb")
    answer = lambda day: [(found["document_id"], found["value_text"]) for found in creditor("가나", "2. 채권자", day)]  # noqa: E731
    assert answer("2023-08-17") == []
    assert answer("2023-08-22") == [("DART-1", "농협은행, 경남은행")]
    assert answer("2023-08-23") == [("DART-2", "농협은행, 국민은행")]


def test_only_the_visible_version_and_its_prior_body_can_explain_a_correction(tmp_path):
    database = tmp_path / "facts.duckdb"
    (tmp_path / "1.zip").write_bytes(zipped(GUARANTEE.format(creditor="가은행")))
    (tmp_path / "2.zip").write_bytes(zipped(LINKED.format(creditor="농협은행, 국민은행")))
    rows = [row("1", "타인에대한채무보증결정", published_at="2023-08-18"), row("2", "[기재정정]타인에대한채무보증결정")]
    fact_build.build(rows, tmp_path, database)
    original, = lookup(database)("가나", "2. 채권자", "2023-08-22")
    assert original["comparisons"] == [] and original["decision"] == "supported"
    changed, = lookup(database)("가나", "2. 채권자", "2023-08-23")
    prior, new = changed["comparisons"]
    assert prior["decision"] == "abstain" and prior["body"]["document_id"] == "DART-1"
    assert prior["body"]["value_text"] == "가은행" and prior["statement"]["value_text"] == "농협은행, 경남은행"
    assert prior["statement"]["document_id"] == "DART-2" and prior["statement"]["row_no"] == 1
    assert new["decision"] == changed["decision"] == "supported"
    assert new["body"]["document_id"] == "DART-2" and new["body"]["table_no"] == 2


def test_the_previous_value_has_its_own_receipt_and_day_even_when_another_event_was_filed_that_day(tmp_path):
    title = "타인에대한채무보증결정"
    first, target, correction = "20230818000001", "20230818000002", "20230823000003"
    rows = [{**row(n, title, published_at="2023-08-18"), "corp_code": "00123456"} for n in (first, target)]
    rows.append(row(correction, "[기재정정]" + title))
    versions = {correction: {**rows[-1], "dart_corp_code": "00123456", "first_receipt_no": target, "first_published_at": "2023-08-18"}}
    for n, bank in [(first, "가은행"), (target, "나은행")]:
        (tmp_path / f"{n}.zip").write_bytes(zipped(GUARANTEE.format(creditor=bank)))
    (tmp_path / f"{correction}.zip").write_bytes(zipped(LINKED.format(creditor="농협은행, 국민은행")))
    database = tmp_path / "facts.duckdb"
    fact_build.build(rows, tmp_path, database, versions=versions)
    changed, other = lookup(database)("가나", "2. 채권자", "2023-08-23")
    assert other["document_id"] == "DART-" + first and not other["comparisons"]
    prior = changed["comparisons"][0]
    assert prior["body"]["document_id"] == "DART-" + target and prior["body"]["value_text"] == "나은행"
    assert prior["body"]["source_url"].endswith(target) and str(prior["body"]["published_at"]) == "2023-08-18"
    assert prior["statement"]["source_url"].endswith(correction) and str(prior["statement"]["published_at"]) == "2023-08-23"


def test_direct_correction_cell_queries_keep_the_blank_prior_and_accept_an_equivalent_new_date(tmp_path):
    from riskgraph.adapters.fact_store import standing_facts
    from riskgraph.application.fact_lookup import as_of

    database = tmp_path / "facts.duckdb"
    (tmp_path / "1.zip").write_bytes(zipped(GUARANTEE.replace("채권자", "기일").format(creditor="2023-07-28")))
    correction = LINKED.replace("채권자", "기일").replace("농협은행, 경남은행", "-").replace("농협은행, 국민은행", "2023.08.23")
    (tmp_path / "2.zip").write_bytes(zipped(correction.format(creditor="2023년 8월 23일")))
    rows = [row("1", "타인에대한채무보증결정", published_at="2023-08-18"), row("2", "[기재정정]타인에대한채무보증결정")]
    fact_build.build(rows, tmp_path, database)
    read = standing_facts(database)
    before, after = [as_of(read, "가나", "", "2023-08-23", row_key="2. 기일", column=col)[0] for col in ("정정전", "정정후")]
    assert before["value_text"] == "-" and before["decision"] == "abstain" and "빈" in before["check_note"]
    assert before["comparisons"][0]["body"]["value_text"] == "2023-07-28"
    assert after["decision"] == "supported" and after["comparisons"][0]["body"]["value_text"] == "2023년 8월 23일"
    body, = as_of(read, "가나", "2. 기일", "2023-08-23")
    assert body["decision"] == "supported" and body["value_text"] == "2023년 8월 23일"


def test_a_numbered_note_checks_only_its_referenced_term_and_keeps_the_original_location(tmp_path):
    from hashlib import sha256

    from bench_corpus import body_text

    first = GUARANTEE.replace("채권자", "원금상환방법").format(creditor="연 3%")
    revision = LINKED.replace("채권자", "원금상환방법").format(creditor="연 4%")
    revision = revision.replace("농협은행, 경남은행", "&lt;정정전 2.&gt; 참조").replace("농협은행, 국민은행", "&lt;정정후 2.&gt; 참조")
    notes = "&lt;정정전 2.&gt; 연 3% &lt;정정후 2.&gt; 연복리 4% &lt;정정전 3.&gt; 별도 항목"
    source = zipped(revision.replace("</body>", notes + "</body>"))
    (tmp_path / "1.zip").write_bytes(zipped(first))
    (tmp_path / "2.zip").write_bytes(source)
    rows = [row("1", "타인에대한채무보증결정", published_at="2023-08-18"), row("2", "[기재정정]타인에대한채무보증결정")]
    database = tmp_path / "facts.duckdb"
    fact_build.build(rows, tmp_path, database)
    body, = lookup(database)("가나", "2. 원금상환방법", "2023-08-23")
    before, after = body["comparisons"]
    assert before["decision"] == "supported"
    assert body["value_text"] == "연 4%" and body["decision"] == "abstain" and "주석" in body["check_note"]
    statement = after["statement"]
    assert statement["value_text"] == "<정정후 2.> 참조"
    note, text = statement["note"], body_text(source)[0]
    assert note["body_sha256"] == sha256(text.encode()).hexdigest()
    assert note["text"] == text[note["start_pos"]:note["end_pos"]] == "연복리 4%"


def test_a_missing_source_value_only_holds_the_affected_cell(tmp_path, monkeypatch):
    from bench_corpus import body_text

    text = GUARANTEE.format(creditor="가은행").replace("</body>", "<table><tr><td>2. 채권자</td><td>나은행</td></tr></table></body>")
    (tmp_path / "1.zip").write_bytes(zipped(text))
    monkeypatch.setattr(fact_build.bench_corpus, "body_text", lambda raw: (body_text(raw)[0].replace("나은행", ""), "가나"))
    database = tmp_path / "facts.duckdb"
    fact_build.build([row("1", "타인에대한채무보증결정")], tmp_path, database)
    good, missing = lookup(database)("가나", "2. 채권자", "2023-08-23")
    assert good["table_no"] == 0 and good["decision"] == "supported" and good["check_note"] is None
    assert missing["table_no"] == 1 and missing["decision"] == "abstain" and "원문" in missing["check_note"]


def test_both_the_catalog_and_the_lookup_take_the_latest_report_per_reporter_before_filtering(tmp_path):
    from riskgraph.adapters.fact_store import catalog

    title = "주식등의대량보유상황보고서(일반)"
    database = tmp_path / "facts.duckdb"
    rows = []
    for receipt, reporter, label in [("1", "가법인", "종전항목"), ("2", "나법인", "다른항목"), ("3", "가법인", "새항목")]:
        rows.append(row(receipt, title, company="가나", published_at=f"2023-08-0{receipt}"))
        (tmp_path / f"{receipt}.zip").write_bytes(zipped(f"""
            <table><tr><td>연번</td><td>성명 (명칭)</td><td>보고자와의 관계</td></tr>
            <tr><td>1</td><td>{reporter}</td><td>본인</td></tr>
            <tr><td>2</td><td>기타법인</td><td>특수관계인</td></tr></table>
            <table><tr><td>{label}</td><td>10</td></tr></table>"""))
    fact_build.build(rows, tmp_path, database)
    read = lookup(database)
    assert read("가나", "종전항목", "2023-08-02")[0]["document_id"] == "DART-1"
    assert read("가나", "종전항목", "2023-08-03") == []
    assert read("가나", "다른항목", "2023-08-03")[0]["reporter"] == "나법인"
    entries = catalog(database)(company="가나", day="2023-08-03")
    assert {item["item_path"] for item in entries} == {"", "다른항목", "새항목"}
    assert len(entries) == 6
    assert {item["item_path"]: (item["has_number"], item["has_day"]) for item in entries if item["item_path"]} == {
        "다른항목": (True, False), "새항목": (True, False)}
    assert not any(item["has_number"] or item["has_day"] for item in entries if item["column_name"] == "성명 (명칭)")


def test_a_company_is_found_by_every_name_that_its_filings_carry(tmp_path):
    """The regulator's code joins the names. A filing stored without the code belongs to the company of the same name."""
    from riskgraph.adapters.fact_store import catalog, reader

    rows = []
    for receipt, name, day, code in [("1", "가나", "2022-03-02", "00123456"), ("2", "가나", "2022-05-02", None),
                                     ("3", "다라(주)", "2023-03-02", "00123456"), ("4", "마바", "2023-03-03", None)]:
        rows.append({**row(receipt, "금전대여결정", published_at=day), "corp_code": code})
        (tmp_path / f"{receipt}.zip").write_bytes(zipped(f"""<html><body>{name}/금전대여결정/({day.replace("-", ".")})금전대여결정
            <table><tr><td>이율(%)</td><td>{receipt}.5</td></tr></table></body></html>"""))
    database = tmp_path / "facts.duckdb"
    fact_build.build(rows, tmp_path, database)
    read = lookup(database)
    for name in ("가나", "다라(주)"):
        assert [found["value_text"] for found in read(name, "이율(%)", "2023-12-31")] == ["3.5", "2.5", "1.5"]
        assert [found["company"] for found in read(name, "이율(%)", "2022-12-31")] == ["가나", "가나"]
        assert len(catalog(database)(company=name, day="2023-12-31")) == 1
    assert [(c["company"], c["names"], c["documents"], str(c["first_day"]), str(c["last_day"])) for c in reader(database, "fact_companies")()] == [
        ("다라(주)", ["가나", "다라(주)"], 3, "2022-03-02", "2023-03-02"), ("마바", ["마바"], 1, "2023-03-03", "2023-03-03")]


def test_pledge_totals_follow_the_latest_report_and_the_miscounted_total_is_flagged(tmp_path):
    active = fact_build.ROOT / ".scratch/dev03-etl/active.json"
    if not active.is_file():
        pytest.skip("the local snapshot with the pledge reports is not on this machine")
    report = fact_build.build([], tmp_path, tmp_path / "facts.duckdb", extra=fact_build.pledge_documents(active))
    total = lookup(tmp_path / "facts.duckdb")
    shares = lambda day: [(found["document_id"], int(found["value_number"])) for found in total("영풍제지", "합계(주식등의 수)", day)]  # noqa: E731
    assert report["documents"] == 4
    assert shares("2023-08-17") == [("DART-20230706000443", 12791667)]
    assert shares("2023-08-18") == [("DART-20230818000424", 13256667)]
    july, = total("대양금속", "합계(주식등의 수)", "2023-07-25")
    assert july["decision"] == "qualified" and july["value_text"] == "5,089,947"
    assert july["sum"] == 5089957 and july["sum"] - july["value_number"] == 10
    assert "5089957" in july["check_note"]
    assert [(part["table_no"], part["row_no"]) for part in july["parts"]] == [(1, n) for n in range(1, 9)]
    assert all(p["document_id"] == july["document_id"] and p["column_name"] == "주식등의 수" for p in july["parts"])
    ratio, = total("대양금속", "합계(비율)", "2023-07-25")
    assert ratio["decision"] == "supported" and ratio["check_note"] is None
    august, = total("대양금속", "합계(주식등의 수)", "2023-08-22")
    assert august["decision"] == "supported" and august["value_number"] == august["sum"] == 5089957
    with duckdb.connect(str(tmp_path / "facts.duckdb"), read_only=True) as database:
        assert ("DART-20230725000371", "sum", "합계(주식등의 수)", "합계(주식등의 수): 행의 합 5089957, 기재 5089947") in database.table("rg_fact.check_failure").fetchall()
        assert database.table("rg_fact.fact").filter("column_name LIKE '%생년월일%'").fetchall() == []


PLEDGED = """<html><body><table>
<tr><td>연번</td><td>성명 (명칭)</td><td>보고자와의 관계</td><td>주식등의 수</td><td>계약의 종류</td></tr>
<tr><td>1</td><td>주식회사 나법인</td><td>본인</td><td>800</td><td>근질권설정</td></tr>
<tr><td>2</td><td>주식회사 나법인</td><td>본인</td><td>{second}</td><td>근질권설정</td></tr>
<tr><td colspan="2">합계(주식등의 수)</td><td colspan="3">1,000</td></tr></table></body></html>"""


def test_the_product_reads_a_pledged_total_only_from_a_current_fact_store(tmp_path, monkeypatch):
    from riskgraph.adapters import analysis_runtime
    from riskgraph.application.analysis import AnalysisUnavailable
    from riskgraph.application.fact_lookup import pledged_total

    (tmp_path / "1.zip").write_bytes(zipped(PLEDGED.format(second="210")))
    title = "주식등의대량보유상황보고서(일반)"
    fact_build.build([row("1", title, company="가나", published_at="2023-08-18")], tmp_path, tmp_path / "new/facts.duckdb")
    ports, question = analysis_runtime.LocalAnalysisPorts(), "담보로 맡긴 가나 주식은 모두 몇 주인가요?"
    ask = lambda day: pledged_total(ports.catalog, ports.standing_facts, "가나", question, day, {"DART-1"})  # noqa: E731
    monkeypatch.setattr(analysis_runtime, "ROOT", tmp_path)
    monkeypatch.delenv("RISKGRAPH_FACTS", raising=False)
    with pytest.raises(AnalysisUnavailable):
        ask("2023-08-18")
    for unusable in ("missing.duckdb", "../facts.duckdb"):
        monkeypatch.setenv("RISKGRAPH_FACTS", unusable)
        with pytest.raises(AnalysisUnavailable):
            ask("2023-08-18")
    monkeypatch.setenv("RISKGRAPH_FACTS", "new/facts.duckdb")
    found = ask("2023-08-18")
    assert (found["value"], found["row_sum"], found["decision"], found["holder"]) == ("1,000", "1,010", "qualified", "주식회사 나법인")
    assert ask("2023-08-17") == {"status": "not_stored"}
    with duckdb.connect(str(tmp_path / "new/facts.duckdb")) as database:
        database.execute("ALTER TABLE rg_fact.fact DROP COLUMN source_missing")
    with pytest.raises(AnalysisUnavailable):
        ask("2023-08-18")


def test_the_four_total_questions_get_the_value_that_stood_on_each_day(tmp_path):
    from riskgraph.adapters.analysis_runtime import LocalAnalysisPorts
    from riskgraph.adapters.fact_store import catalog, standing_facts
    from riskgraph.application.analysis import largest_holder
    from riskgraph.application.fact_lookup import pledged_total

    active = fact_build.ROOT / ".scratch/dev03-etl/active.json"
    if not active.is_file():
        pytest.skip("the local snapshot with the pledge reports is not on this machine")
    database = tmp_path / "facts.duckdb"
    fact_build.build([], tmp_path, database, extra=fact_build.pledge_documents(active))
    filings = {f"DART-{receipt}" for receipt in ("20230706000443", "20230725000371", "20230818000424", "20230822000285")}

    library = LocalAnalysisPorts().evidence()

    def found(company, question, day):
        answer = pledged_total(catalog(database), standing_facts(database), company, question, day, filings, largest_holder(library, company, day))
        return answer["value"], answer["row_sum"], answer["decision"], answer["contracts"], answer["published_at"]

    youngpoong = "대양금속이 담보로 맡긴 영풍제지 주식은 모두 몇 주인가요?"
    daeyang = "대양홀딩스컴퍼니가 담보로 맡긴 대양금속 주식은 모두 몇 주인가요?"
    after = ("13,256,667", "13,256,667", "supported", 5, "2023-08-18")
    assert found("영풍제지", youngpoong, "2023-08-31") == found("영풍제지", youngpoong, "2023-08-18") == after  # A11
    assert found("영풍제지", youngpoong, "2023-08-17") == ("12,791,667", "12,791,667", "supported", 4, "2023-07-06")  # A12
    # The public app once answered the question about 영풍제지 with one contract of 465,000 shares.
    for company, holder, days in (("영풍제지", youngpoong, ("2023-07-06", "2023-08-17", "2023-08-18", "2023-08-31")),
                                  ("대양금속", daeyang, ("2023-07-25", "2023-08-21", "2023-08-22", "2023-08-31"))):
        by_role = f"최대주주가 담보로 맡긴 {company} 주식은 모두 몇 주인가요?"
        assert [found(company, by_role, day) for day in days] == [found(company, holder, day) for day in days]
    assert found("대양금속", daeyang, "2023-08-21") == ("5,089,947", "5,089,957", "qualified", 8, "2023-07-25")  # A16
    corrected = ("5,089,957", "5,089,957", "supported", 8, "2023-08-22")
    assert found("대양금속", daeyang, "2023-08-31") == found("대양금속", daeyang, "2023-08-22") == corrected  # A17


HEADED = """<html><body>가나/유상증자결정/(2023.08.18)유상증자결정
<table><tr><td colspan="2">구분</td><td>인수비율</td></tr>
<tr><td>대표주관회사</td><td>가나증권</td><td>60.0%</td></tr>
<tr><td>공동주관회사</td><td>다라증권</td><td>40.0%</td></tr></table></body></html>"""


def test_confirmed_proposals_are_stored_apart_from_rule_read_facts(tmp_path):
    raw, cache = tmp_path / "raw", tmp_path / "proposals"
    raw.mkdir()
    cache.mkdir()
    (raw / "1.zip").write_bytes(zipped(HEADED))
    unread = fact_build.document(row("1", "유상증자결정"), zipped(HEADED))["unread_rows"]
    proposals = [{"value": "r1c2", "labels": ["r1c0", "r1c1", "r0c1"]}, {"value": "r2c2", "labels": ["r1c1"]}]
    (cache / "1.json").write_text(__import__("json").dumps({"0": {"proposals": proposals, "usage": {}}}), encoding="utf-8")
    report = fact_build.build([row("1", "유상증자결정")], raw, tmp_path / "facts.duckdb", proposals=cache)
    assert unread == 2 and report["proposed_facts"] == 1 and report["recovered_rows"] == 1
    assert report["proposal_rejections"] == {"label_not_aligned": 1}
    with duckdb.connect(str(tmp_path / "facts.duckdb"), read_only=True) as database:
        stored = database.table("rg_fact.fact").filter("origin = 'proposal'").fetchall()
    assert [(found[4], found[5], found[6]) for found in stored] == [("대표주관회사 / 가나증권", "인수비율", "60.0%")]


def test_behaviours_are_collected_as_cases_from_the_version_that_stands(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "1.zip").write_bytes(zipped(GUARANTEE.format(creditor="농협은행, 경남은행")))
    (raw / "2.zip").write_bytes(zipped(LINKED.format(creditor="농협은행, 국민은행")))
    (raw / "3.zip").write_bytes(zipped(HEADED.replace("유상증자결정", "거래처와의거래중단")))
    (raw / "4.zip").write_bytes(zipped(HEADED.replace("유상증자결정", "불성실공시법인지정")))
    rows = [row("1", "타인에대한채무보증결정", published_at="2023-08-18"), row("2", "[기재정정]타인에대한채무보증결정"),
            row("3", "거래처와의거래중단"), row("4", "불성실공시법인지정(공시불이행)")]
    report = fact_build.build(rows, raw, tmp_path / "facts.duckdb")
    day = __import__("datetime").date
    with duckdb.connect(str(tmp_path / "facts.duckdb"), read_only=True) as database:
        cases = database.table("rg_fact.behavior_case").order("document_id, behavior").fetchall()
    # the guarantee keeps the day it was first filed; a 주의 사건 such as an unfaithful-disclosure designation is no behaviour
    assert [case[:7] for case in cases] == [
        ("DART-2", "가나", day(2023, 8, 23), day(2023, 8, 23), "correction", None, None),
        ("DART-2", "가나", day(2023, 8, 18), day(2023, 8, 23), "debt_guarantee", "자기자본대비(%)", 51.65),
        ("DART-3", "가나", day(2023, 8, 23), day(2023, 8, 23), "customer_loss", None, None)]
    before = cases_on(tmp_path / "facts.duckdb", "2023-08-22")
    assert [case["document_id"] for case in before] == ["DART-1"] and report["cases"] == {"correction": 1, "customer_loss": 1, "debt_guarantee": 1}


def test_what_identifies_a_person_is_left_out_once_and_counted_on_every_path():
    stated = GUARANTEE.replace("자기자본대비(%)", "대표자 생년월일").replace("51.65", "1970.01.01")
    read = fact_build.document(row("1", "타인에대한채무보증결정"), zipped(stated.format(creditor="농협은행")))
    assert read["personal_dropped"] == 1 and read["failures"] == []
    assert not [fact for fact in read["facts"] if "생년월일" in "".join(fact.path)]
    pointed = HEADED.replace("인수비율", "출생년월").replace("60.0%", "1970.01.01")
    proposals = {"0": {"proposals": [{"value": "r1c2", "labels": ["r1c0", "r1c1", "r0c1"]}], "usage": {}}}
    read = fact_build.document(row("2", "유상증자결정"), zipped(pointed), proposals)
    assert read["proposed"] == [] and read["personal_dropped"] == 1


def test_a_chain_of_corrections_leaves_only_the_newest_version_standing(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "1.zip").write_bytes(zipped(GUARANTEE.format(creditor="가은행")))
    (raw / "2.zip").write_bytes(zipped(LINKED.replace("<td>2023-08-18</td>", "<td>2023-08-10</td>").format(creditor="나은행")))
    (raw / "3.zip").write_bytes(zipped(LINKED.format(creditor="다은행")))  # names the day of the correction before it
    rows = [row("1", "타인에대한채무보증결정", published_at="2023-08-10"),
            row("2", "[기재정정]타인에대한채무보증결정", published_at="2023-08-18"), row("3", "[기재정정]타인에대한채무보증결정")]
    report = fact_build.build(rows, raw, tmp_path / "facts.duckdb")
    creditor = lookup(tmp_path / "facts.duckdb")
    answer = lambda day: [(found["document_id"], found["value_text"]) for found in creditor("가나", "2. 채권자", day)]  # noqa: E731
    assert [answer(day) for day in ("2023-08-17", "2023-08-18", "2023-08-23")] == [
        [("DART-1", "가은행")], [("DART-2", "나은행")], [("DART-3", "다은행")]]
    cases = [(case["document_id"], str(case["decided_on"])) for case in cases_on(tmp_path / "facts.duckdb", "2023-08-31")
             if case["behavior"] == "debt_guarantee"]
    assert cases == [("DART-3", "2023-08-10")] and report["cases"]["debt_guarantee"] == 1


def test_filings_of_a_renamed_company_are_kept_together_by_its_company_code(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "1.zip").write_bytes(zipped(GUARANTEE.format(creditor="가은행")))
    (raw / "2.zip").write_bytes(zipped(GUARANTEE.replace("가나/", "새이름/").format(creditor="나은행")))
    rows = [{**row("1", "타인에대한채무보증결정", published_at="2022-03-02"), "corp_code": "00123456"},
            {**row("2", "타인에대한채무보증결정", published_at="2023-03-02"), "dart_corp_code": "00123456"}]
    fact_build.build(rows, raw, tmp_path / "facts.duckdb")
    cases = cases_on(tmp_path / "facts.duckdb", "2023-12-31")
    assert sorted((case["company"], case["corp_code"]) for case in cases) == [("가나", "00123456"), ("새이름", "00123456")]


def test_case_publications_keep_the_first_filing_and_exclude_reference_correction_rows(tmp_path):
    from riskgraph.adapters.fact_store import reader

    original = row("1", "타인에대한채무보증결정", published_at="2023-08-18")
    correction = row("2", "[기재정정]타인에대한채무보증결정")
    (tmp_path / "1.zip").write_bytes(zipped(GUARANTEE.format(creditor="농협은행, 경남은행")))
    (tmp_path / "2.zip").write_bytes(zipped(LINKED.format(creditor="농협은행, 국민은행")))
    database = tmp_path / "facts.duckdb"
    fact_build.build([original, correction], tmp_path, database)
    publications = reader(database, "fact_case_publications")
    before, = publications(day="2023-08-22")
    after, = publications(day="2023-08-23")
    assert before["document_id"] == "DART-1" and not before["original_ids"]
    assert after["document_id"] == "DART-2" and after["original_ids"] == ["DART-1"]
    assert after["decided_on"] == before["published_at"] < after["published_at"]


def test_missing_body_of_a_second_original_is_not_proof_the_first_one_was_corrected(tmp_path):
    from riskgraph.adapters.fact_store import reader

    title = "주요사항보고서(감자결정)"
    first = row("1", title, published_at="2023-08-18")
    other = {**first, "receipt_no": "2"}
    correction = row("3", "[기재정정]" + title)
    sources = [{**item, "dart_corp_code": "00123456"} for item in (first, other, correction)]
    (tmp_path / "1.zip").write_bytes(zipped("<p>감자결정</p>"))
    (tmp_path / "3.zip").write_bytes(zipped("<p>정정대상 공시서류의 최초제출일 : 2023-08-18</p>"))
    db = tmp_path / "facts.duckdb"
    fact_build.build([first, correction], tmp_path, db, titles=sources)
    query = reader(db, "fact_case_publications")
    assert [d["document_id"] for d in query(day="2023-08-22")] == ["DART-1"]
    standing = query(day="2023-08-23")
    assert [d["document_id"] for d in standing] == ["DART-1", "DART-3"]
    assert all(d["corp_code"] == "00123456" and not d["original_ids"] for d in standing)


@pytest.mark.parametrize("change", [
    {"dart_corp_code": "00999999"}, {"dart_corp_code": ""}, {"published_at": "2023-08-24"}, {"title": "금전대여결정"}, {},
])
def test_a_conflicting_or_duplicate_source_cannot_reassign_a_filing(tmp_path, change):
    entry = {**row("1", "감자결정"), "corp_code": "00123456"}
    source = {**entry, "dart_corp_code": entry["corp_code"], **change}
    (tmp_path / "1.zip").write_bytes(zipped("<p>감자결정</p>"))
    with pytest.raises(ValueError, match="DART"):
        fact_build.build([entry], tmp_path, tmp_path / "facts.duckdb", titles=[source] if change else [source, source])


def test_the_dart_index_identifies_an_older_body_outside_the_local_title_history(tmp_path):
    from riskgraph.adapters.fact_store import reader

    title = "타인에대한채무보증결정"
    first = row("20171024000001", title, published_at="2017-10-24")
    later = {**row("20230823000002", "[기재정정]" + title), "corp_code": "00123456"}
    (tmp_path / "20171024000001.zip").write_bytes(zipped(GUARANTEE.format(creditor="가은행")))
    (tmp_path / "20230823000002.zip").write_bytes(zipped(LINKED.replace("2023-08-18", "2017-10-24").format(creditor="나은행")))
    db = tmp_path / "facts.duckdb"
    versions = {first["receipt_no"]: {**first, "dart_corp_code": later["corp_code"]}}
    fact_build.build([first, later], tmp_path, db, versions=versions)
    case, = reader(db, "fact_case_publications")(day="2023-08-23")
    assert case["document_id"] == "DART-20230823000002" and case["original_ids"] == ["DART-20171024000001"]


def test_the_first_submission_and_first_publication_can_be_on_different_days(tmp_path):
    from riskgraph.adapters.fact_store import reader

    title = "주요사항보고서(감자결정)"
    first = row("20230622000001", title, published_at="2023-06-23")
    later = row("20230823000002", "[기재정정]" + title)
    versions = {later["receipt_no"]: {**later, "dart_corp_code": "00123456",
                "first_receipt_no": first["receipt_no"], "first_published_at": "2023-06-23"}}
    (tmp_path / "20230622000001.zip").write_bytes(zipped("<p>감자결정</p>"))
    (tmp_path / "20230823000002.zip").write_bytes(zipped("<p>정정대상 공시서류의 최초제출일 : 2023-06-22</p>"))
    db = tmp_path / "facts.duckdb"
    fact_build.build([{**first, "corp_code": "00123456"}, later], tmp_path, db, versions=versions)
    query = reader(db, "fact_case_publications")
    assert not query(day="2023-06-22")
    before, = query(day="2023-06-23")
    after, = query(day="2023-08-23")
    assert str(before["decided_on"]) == "2023-06-23"
    assert str(after["decided_on"]) == "2023-06-22" and after["original_ids"] == [before["document_id"]]


@pytest.fixture
def conflicting_corrections(tmp_path):
    title = "타인에대한채무보증결정"
    ids = ["20220128000001", "20220303000002", "20220404000003", "20220405000004"]
    days = ["2022-01-28", "2022-03-03", "2022-04-04", "2022-04-05"]
    rows, versions = [], {}
    for i, (receipt, day) in enumerate(zip(ids, days, strict=True)):
        entry = row(receipt, title if i < 2 else "[기재정정]" + title, published_at=day)
        rows.append({**entry, "corp_code": "00123456"})
        body = GUARANTEE
        if i >= 2:
            body = LINKED.replace("2023-08-18", days[0])
            versions[receipt] = {**entry, "dart_corp_code": "00123456", "first_receipt_no": ids[1], "first_published_at": days[1]}
        (tmp_path / f"{receipt}.zip").write_bytes(zipped(body.format(creditor=f"은행{i}")))
    database = tmp_path / "facts.duckdb"
    report = fact_build.build(rows, tmp_path, database, versions=versions)
    return database, report


def test_a_conflicting_target_is_recorded_without_replacing_or_adding_a_decision(conflicting_corrections):
    database, report = conflicting_corrections
    assert report["cases"] == {"debt_guarantee": 2, "correction": 2}
    for day in ("2022-04-03", "2022-04-04", "2022-04-05"):
        values = lookup(database)("가나", "2. 채권자", day)
        assert {value["value_text"] for value in values} == {"은행0", "은행1"}


def test_a_conflicting_target_is_reported_separately_from_a_missing_original(conflicting_corrections):
    from riskgraph.adapters.fact_store import reader

    database, report = conflicting_corrections
    assert report["failures"].get("correction_target") == 2
    assert reader(database, "fact_missing_originals")() == []


@pytest.mark.parametrize("query", ["fact_eval_links", "fact_eval_pairs"])
def test_two_held_corrections_do_not_become_each_others_previous_version(conflicting_corrections, query):
    from riskgraph.adapters.fact_store import reader

    database, _ = conflicting_corrections
    assert reader(database, query)() == []


def test_questions_asking_for_a_standing_value_are_not_seeded_from_held_corrections(conflicting_corrections):
    from riskgraph.adapters.fact_store import reader

    database, _ = conflicting_corrections
    sample = reader(database, "fact_eval_sample")(size=100)
    assert {item["document_id"] for item in sample} == {"DART-20220128000001", "DART-20220303000002"}
