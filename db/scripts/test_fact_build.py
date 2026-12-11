import io
import zipfile

import duckdb

import fact_build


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
    assert differs["failures"] == [("correction", "2. 채권자: 정정후 '농협은행, 국민은행', 본문 '농협은행, 경남은행'")]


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
        assert database.table("rg_fact.check_failure").fetchall() == [("DART-3", "correction", "2. 채권자: 정정후 '농협은행, 국민은행', 본문 '농협은행, 경남은행'")]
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
    assert fact_build.correction_failures(same_day) == [] and fact_build.correction_failures(part) == []
    assert fact_build.correction_failures(other_day) == ["5. 예정일자: 정정후 '2023년 8월 22일', 본문 '2023-08-23'"]


LINKED = CORRECTION.replace("<table><tr><td>정정항목", "<table><tr><td>2. 정정관련 공시서류제출일</td><td>2023-08-18</td></tr></table>\n<table><tr><td>정정항목")


def lookup(database):
    from riskgraph.adapters.fact_store import live_facts
    from riskgraph.application.fact_lookup import as_of

    return lambda company, item, day: as_of(live_facts(database), company, item, day)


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


def test_pledge_totals_follow_the_latest_report_and_the_miscounted_total_is_flagged(tmp_path):
    import pytest

    active = fact_build.ROOT / ".scratch/dev03-etl/active.json"
    if not active.is_file():
        pytest.skip("the local snapshot with the pledge reports is not on this machine")
    report = fact_build.build([], tmp_path, tmp_path / "facts.duckdb", extra=fact_build.pledge_documents(active))
    total = lookup(tmp_path / "facts.duckdb")
    shares = lambda day: [(found["document_id"], int(found["value_number"])) for found in total("영풍제지", "합계(주식등의 수)", day)]  # noqa: E731
    assert report["documents"] == 4
    assert shares("2023-08-17") == [("DART-20230706000443", 12791667)]
    assert shares("2023-08-18") == [("DART-20230818000424", 13256667)]
    with duckdb.connect(str(tmp_path / "facts.duckdb"), read_only=True) as database:
        assert ("DART-20230725000371", "sum", "합계(주식등의 수): 행의 합 5089957, 기재 5089947") in database.table("rg_fact.check_failure").fetchall()
        assert database.table("rg_fact.fact").filter("column_name LIKE '%생년월일%'").fetchall() == []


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
    (raw / "3.zip").write_bytes(zipped(HEADED.replace("유상증자결정", "불성실공시법인지정예고")))
    rows = [row("1", "타인에대한채무보증결정", published_at="2023-08-18"), row("2", "[기재정정]타인에대한채무보증결정"),
            row("3", "불성실공시법인지정예고(공시불이행)")]
    report = fact_build.build(rows, raw, tmp_path / "facts.duckdb")
    with duckdb.connect(str(tmp_path / "facts.duckdb"), read_only=True) as database:
        cases = database.table("rg_fact.behavior_case").order("document_id, behavior").fetchall()
    assert [(case[0], case[3], case[4], case[5]) for case in cases] == [
        ("DART-2", "correction", None, None), ("DART-2", "debt_guarantee", "자기자본대비(%)", 51.65),
        ("DART-3", "unfaithful_disclosure", None, None)]
    assert report["cases"] == {"correction": 1, "debt_guarantee": 1, "unfaithful_disclosure": 1}


def test_personal_identity_columns_are_never_stored(tmp_path):
    personal = HEADED.replace("인수비율", "생년월일(사업자등록번호 등)").replace("60.0%", "1970.01.01").replace("40.0%", "1980.02.02")
    assert [fact for fact in fact_build.document(row("1", "담보"), zipped(personal))["facts"] if "생년월일" in (fact.column or "")] == []
    assert fact_build.personal("주소(본점소재지)") and not fact_build.personal("채무보증금액(원)")


def test_nothing_personal_can_reach_the_database_whatever_path_it_came_by(tmp_path):
    from riskgraph.domain.table_facts import Fact

    assert fact_build.personal("출생년월") and fact_build.personal("휴대전화") and fact_build.personal("", "800101-1234567")
    assert not fact_build.personal("생산능력(톤)", "134-81-32459")
    leaked = {"document_id": "DART-9", "company": "가나", "form": "담보", "base_form": "담보", "published_at": "2023-08-18",
              "corrects_day": None, "source_url": "u", "tables": 1, "rows": 1, "unread_rows": 0, "failures": [],
              "facts": [Fact(0, 0, ("생년월일",), None, None, "1970.01.01", None, "1970-01-01", None)]}
    import pytest

    with pytest.raises(ValueError, match="personal"):
        fact_build.build([], tmp_path, tmp_path / "facts.duckdb", extra=[({}, leaked)])
    assert not (tmp_path / "facts.duckdb").exists()
