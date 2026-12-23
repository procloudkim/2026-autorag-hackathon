from datetime import date
import io
import json
import zipfile

import old_names


def zipped(body: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("doc.xml", body.encode("cp949"))
    return buffer.getvalue()


NOTICE = """<html><head><title>{short}/상호변경안내/(2020.05.27)상호변경안내</title></head><body>{corrects}
<table><tr><td rowspan="4">1. 변경내용</td><td rowspan="2">가. 변경전</td><td>국문</td><td colspan="2">{before}</td></tr>
<tr><td>영문</td><td colspan="2">Before Co., Ltd.</td></tr>
<tr><td rowspan="2">나. 변경후</td><td>국문</td><td colspan="2">{after}</td></tr>
<tr><td>영문</td><td colspan="2">After Co., Ltd.</td></tr>
<tr><td colspan="3">3. 주주총회일</td><td colspan="2">2020-05-27</td></tr></table></body></html>"""
CORRECTS = "<table><tr><td>2. 정정관련 공시서류제출일</td><td>{}</td></tr></table>"


def notice(day: str, short: str, before: str, after: str, corrects: str = "", number: int = 1) -> dict:
    row = {"stock_code": "000010", "company": "지금이름", "title": ("[기재정정]" if corrects else "") + "상호변경안내",
           "published_at": day, "receipt_no": f"{day.replace('-', '')}90000{number}"}
    return old_names.notice(row, zipped(NOTICE.format(short=short, before=before, after=after,
                                                      corrects=CORRECTS.format(corrects) if corrects else "")))


def test_a_notice_gives_the_short_name_of_its_day_and_the_full_name_only_where_it_reads_differently():
    first = notice("2020-05-27", "SKC코오롱PI", "에스케이씨코오롱피아이 주식회사", "피아이첨단소재 주식회사")
    second = notice("2022-06-17", "PI첨단소재", "피아이첨단소재(주)", "가나")
    same = notice("2023-06-17", "현대 사료", "현대사료주식회사", "주식회사 카나리아바이오")
    assert old_names.given_up([second, first, same]) == [
        ("SKC코오롱PI", "2020-05-27", "20200527900001"), ("에스케이씨코오롱피아이", "2020-05-27", "20200527900001"),
        ("PI첨단소재", "2022-06-17", "20220617900001"), ("피아이첨단소재", "2022-06-17", "20220617900001"),
        ("현대 사료", "2023-06-17", "20230617900001")]


def test_a_correction_replaces_the_notice_it_names_even_when_it_withdraws_the_change():
    announced = notice("2022-06-29", "엔에스", "주식회사 엔에스", "주식회사 원익피앤이")
    withdrawn = notice("2022-07-20", "엔에스", "주식회사 엔에스", "-", corrects="2022-06-29")
    again = notice("2022-10-05", "엔에스", "주식회사 엔에스", "주식회사 원익피앤이")
    assert old_names.given_up([announced, withdrawn]) == []
    assert old_names.given_up([announced, withdrawn, again]) == [("엔에스", "2022-10-05", "20221005900001")]
    misprinted = notice("2019-03-22", "넥스트리밍", "키네마스터", "넥스트리밍")
    corrected = notice("2019-03-22", "넥스트리밍", "넥스트리밍 주식회사", "키네마스터 주식회사", corrects="2019-03-22", number=2)
    assert old_names.given_up([corrected, misprinted]) == [("넥스트리밍", "2019-03-22", "20190322900002")]


def test_a_notice_about_the_english_name_alone_gives_up_no_name():
    assert old_names.given_up([notice("2023-03-23", "티비씨", "주식회사 티비씨", "주식회사 티비씨")]) == []
    assert old_names.given_up([notice("2023-03-27", "매커스", "-", "-")]) == []


def test_a_body_without_the_form_s_table_is_reported_as_unreadable():
    row = {"stock_code": "000010", "title": "상호변경안내", "published_at": "2020-05-27", "receipt_no": "20200527900001"}
    assert old_names.notice(row, zipped("<html><body>가나/상호변경안내/(2020.05.27)상호변경안내<p>첨부 참조</p></body></html>")) is None


def test_the_exchange_s_own_notice_gives_the_short_name_it_replaced():
    row = {"stock_code": "083790", "title": "기타시장안내(약명및영문명)", "published_at": "2020-09-22", "receipt_no": "20200922900301"}
    body = """<html><body>기타시장안내(약명 및 영문명)<table><tr><td colspan="2">1.종목명</td><td colspan="3">크리스탈지노믹스(주)</td></tr>
<tr><td>주권종류</td><td>변경대상</td><td>변경전</td><td colspan="2">변경후</td></tr>{}
<tr><td>보통주</td><td>영문약명</td><td>CRYSTAL</td><td colspan="2">CrystalGenomics</td></tr></table></body></html>"""
    short = '<tr><td>보통주</td><td>한글약명</td><td>크리스탈</td><td colspan="2">크리스탈지노믹스</td></tr>'
    assert old_names.short_name_replaced(row, zipped(body.format(short))) == [("크리스탈", "2020-09-22", "20200922900301")]
    assert old_names.short_name_replaced(row, zipped(body.format(""))) == []  # only the English name changed
    assert old_names.short_name_replaced(row, zipped("<html><body>첨부 참조</body></html>")) is None


def test_a_company_that_left_the_exchange_may_have_taken_its_present_name_without_a_notice():
    first = notice("2020-05-27", "가나", "주식회사 가나", "슈펙스비앤피 주식회사")
    second = notice("2021-08-19", "슈펙스비앤피", "슈펙스비앤피 주식회사", "파나케이아 주식회사")
    english = notice("2021-09-19", "파나케이아", "-", "-")
    assert old_names.took_its_name_unannounced("헬스커넥트", [second, first, english])
    assert not old_names.took_its_name_unannounced("파나케이아", [second, first, english])
    assert old_names.took_its_name_unannounced("헬스커넥트", [])
    assert not old_names.took_its_name_unannounced("엔에이치기업인수목적19호", [])  # a blank-cheque company is not looked up by its name
    assert not old_names.took_its_name_unannounced("KH 전자", [notice("2022-03-31", "가나", "가나", "케이에이치전자")])


def test_the_name_of_the_day_is_in_the_heading_or_in_the_first_line_of_the_exchange_s_own_notice():
    assert old_names.name_of_the_day(zipped("<html><body>㈜가나/본점소재지변경/(2019.12.05)본점소재지변경</body></html>")) == "가나"
    halt = """<html><body>주권매매거래정지해제<table><tr><td>1.대상종목</td><td>(주)연이비앤티</td><td>보통주</td></tr>
<tr><td>2.해제사유</td><td colspan="2">상장폐지에 따른 정리매매 개시</td></tr></table></body></html>"""
    assert old_names.name_of_the_day(zipped(halt)) == "연이비앤티"
    assert old_names.name_of_the_day(zipped("<html><body>기업지배구조보고서 신고서</body></html>")) == ""


def test_a_report_to_dart_is_read_on_its_cover_because_its_tag_may_hold_a_name_already_given_up():
    cover = "<html><body><company-name>옛이름</company-name>주 요 사 항 보 고 서 금융위원회 귀중 2021년 07월 15일 회 사 명 : 주식회사 새이름 대 표 이 사 : 홍길동</body></html>"
    assert old_names.name_of_the_day(zipped(cover)) == "새이름"
    named = lambda tag, written: old_names.name_of_the_day(zipped(cover.replace("옛이름", tag).replace("주식회사 새이름", written)))  # noqa: E731
    assert named("옛이름", "&cr 새 이름㈜ (구 옛이름(주))") == "새 이름"
    assert named("엘지상사", "(주)LG상사") == named("LG상사", "주식회사 엘지상사") == "엘지상사"  # of two spellings the full one


def test_the_later_reports_to_dart_are_asked_for_apart_from_the_later_exchange_filings(monkeypatch):
    asked = []
    monkeypatch.setattr(old_names, "listed", lambda name, **question: asked.append((name, question)) or ([], 1))
    for board in (old_names.MAIN_BOARD, old_names.DART):
        old_names.later_filings("00100001", date(2026, 12, 22), board)
    (exchange, about_exchange), (dart, about_dart) = asked
    assert exchange != dart  # each answer is saved under its own name
    assert about_exchange["pblntf_detail_ty"] == "I001" and "pblntf_ty" not in about_exchange
    assert about_dart["pblntf_ty"] == "B" and "pblntf_detail_ty" not in about_dart


def test_the_board_is_read_from_the_receipt_number_and_a_filing_about_a_subsidiary_is_left_out():
    rows = [{"receipt_no": receipt, "title": title} for receipt, title in (
        ("20200527800001", "주주총회소집결의"), ("20200527900001", "주주총회소집결의"), ("20200527000001", "주요사항보고서(유상증자결정)"),
        ("20200527800002", "유상증자결정(자회사의 주요경영사항)"), ("20200527800003", "최대주주등소유주식변동신고서"))]
    assert [row["receipt_no"] for row in old_names.own_filings(rows, old_names.MAIN_BOARD)] == ["20200527800001"]
    assert [row["receipt_no"] for row in old_names.own_filings(rows, old_names.KOSDAQ)] == ["20200527900001"]


def filed(written: list[str]) -> tuple[list[dict], dict, list[str]]:
    """Filings a day apart with the name each one writes, and the receipts read so far."""
    filings = [{"receipt_no": f"{place:03}", "published_at": f"day {place:03}"} for place in range(len(written))]
    return filings, dict(zip((filing["receipt_no"] for filing in filings), written)), []


def test_the_last_filing_under_each_former_name_is_found_by_halving_in_whatever_order_the_filings_come():
    filings, written, read = filed(["가나"] * 40 + ["다라"] * 25 + [""] + ["마바"] * 30)
    name_in = lambda filing: read.append(filing["receipt_no"]) or written[filing["receipt_no"]]  # noqa: E731

    def found(some, current):
        read.clear()
        return {(name, day) for name, day, _ in old_names.names_before(some, current, name_in)}

    assert found(filings, "마바") == found(filings[::-1], "마바") == {("가나", "day 039"), ("다라", "day 064")}  # the list answers newest first
    assert len(read) == len(set(read)) < 20
    assert found(filings[70:], "마 바") == set() and read == ["070"]        # one reading when nothing changed
    assert found(filings[:40], "사아") == {("가나", "day 039")}             # changed after the last filing
    assert found([], "사아") == set()
    read.clear()
    near = lambda filing: filing["receipt_no"] in ("038", "040", "063", "066")  # noqa: E731
    old_names.names_before(filings, "마바", name_in, near)
    assert set(read) == {"000", "038", "039", "040", "063", "064", "065", "066"}  # what is already saved narrows the search first


def test_a_heading_that_spells_the_letters_out_is_the_same_name_and_is_kept_as_its_second_spelling():
    filings, written, _ = filed(["LG상사", "LG상사", "엘지상사", "LX인터내셔널", "엘엑스인터내셔널", "LX인터내셔널"])
    assert old_names.names_before(filings, "LX인터내셔널", lambda filing: written[filing["receipt_no"]]) == [
        ("LG상사", "day 002", "001"), ("엘지상사", "day 002", "002")]
    assert old_names.spelled("S&T 중공업") == old_names.spelled("에스앤티중공업") != old_names.spelled("SNT중공업")


def test_the_full_name_comes_from_the_last_report_filed_under_a_name_with_latin_letters():
    filings, written, _ = filed(["KTB투자증권", "KTB투자증권", "다올투자증권", "유진투자증권"])
    reports = [{"receipt_no": f"R{day}", "published_at": f"day {day}"} for day in ("000", "001", "002")]
    written |= {"R000": "아무개증권", "R001": "케이티비투자증권", "R002": "다올투자증권 주식"}
    assert old_names.followed(filings, reports, "유진투자증권", False, lambda filing: written[filing["receipt_no"]]) == [
        ("KTB투자증권", "day 001", "001"), ("케이티비투자증권", "day 001", "R001"), ("다올투자증권", "day 002", "002")]


def test_the_short_name_of_a_company_that_left_is_no_former_name_where_it_only_begins_the_full_one():
    filings, written, _ = filed(["동양생명", "동양생명"])  # a search by a part of the name finds it
    name_in = lambda filing: written[filing["receipt_no"]]  # noqa: E731
    assert old_names.followed(filings, [], "동양생명보험", True, name_in) == []
    assert old_names.followed(filings, [], "동양생명보험", False, name_in) == [("동양생명", "day 001", "001")]  # a listed company did change it
    assert old_names.followed(filings, [], "우리금융생명", True, name_in) == [("동양생명", "day 001", "001")]


def test_the_short_name_a_company_left_with_is_kept_where_the_full_name_writes_its_letters_out():
    filings, written, read = filed(["SK렌터카", "SK렌터카", "SK렌터카", "에스케이렌터카"])
    for filing, title in zip(filings, ("주주총회소집결의", "주주명부폐쇄", "대표이사변경", "기타시장안내 (정리매매절차 재개)")):
        filing["title"] = title
    name_in = lambda filing: read.append(filing["receipt_no"]) or written[filing["receipt_no"]]  # noqa: E731
    # the name is in the company's own last filing, the exchange's notice after it writes the full name but tells the last day
    assert old_names.last_traded_as(filings, "에스케이렌터카", name_in) == [("SK렌터카", "day 003", "002")]
    assert old_names.last_traded_as(filings, "에스케이렌터카", name_in, lambda filing: filing["receipt_no"] == "001") == [("SK렌터카", "day 003", "001")]
    assert old_names.last_traded_as(filings, "에이제이렌터카", name_in) == []  # renamed after it left: that is told elsewhere
    # without word of the last trading days it may have filed on after what is at hand
    later = lambda: [{"published_at": "day 009"}]  # noqa: E731
    assert old_names.last_traded_as(filings[:3], "에스케이렌터카", name_in, later=later) == [("SK렌터카", "day 009", "002")]
    assert old_names.last_traded_as(filings, "에스케이렌터카", name_in, later=later) == [("SK렌터카", "day 003", "002")]
    written["002"] = "에스케이 렌터카"  # the short name is the full one, so nothing more is asked for
    assert old_names.last_traded_as(filings[:3], "에스케이렌터카", name_in, later=lambda: 1 / 0) == []
    written["002"] = "SK렌터카"
    filings[2]["published_at"] = "2021-11-30"  # and one that left years before the later listings did not
    assert old_names.last_traded_as(filings[2:3], "에스케이렌터카", name_in, later=later) == [("SK렌터카", "2021-11-30", "002")]
    read.clear()
    for current in ("한국렌터카", "이화전기공업", "엔에이치기업인수목적19호"):
        assert old_names.last_traded_as(filings, current, name_in) == []
    assert old_names.last_traded_as(filings[3:], "에스케이렌터카", name_in) == [] and not read  # nothing to find, so nothing is read
    assert all(old_names.WRITTEN_OUT.search(name) for name in ("디엘건설", "엘비루셈", "조광아이엘아이", "엔피엑스", "비에프랩스"))
    assert not old_names.NO_HEADING.search("조회공시요구(풍문또는보도)") and not old_names.NO_HEADING.search("불성실공시법인지정예고")
    assert old_names.NO_HEADING.search("주권매매거래정지해제(상장폐지에 따른 정리매매 개시)") and old_names.NO_HEADING.search("관리종목지정")


def test_a_filing_opendart_does_not_have_is_asked_for_once(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(old_names, "WORK", tmp_path)
    monkeypatch.setattr(old_names, "key", lambda: "unused")
    monkeypatch.setattr(old_names.bench_corpus, "official_get", lambda key: lambda receipt: asked.append(receipt) or b"<status>014</status>")
    (tmp_path / "raw").mkdir()
    for _ in range(2):
        unreadable = set()
        assert old_names.body({"receipt_no": "20201106000418"}, unreadable) is None and unreadable == {"20201106000418"}
    assert asked == ["20201106000418"]


def test_one_form_is_picked_out_of_a_listing_sorted_by_form_without_reading_every_page():
    # the list sorts by the form alone: not by the mark of a correction in front of it, nor by the filer's own words after a space
    short_name = "기타시장안내(약명및영문명)"
    titles = ["감사보고서제출"] * 7000 + ["기타시장안내 (주권 상장폐지 우려 예고)", "[기재정정]기타시장안내 (개선기간 부여)"] * 120 \
        + ["기타시장안내(관리종목지정우려종목) (시가총액)"] * 60 + [f"{short_name} (한글약명)", short_name, f"{short_name} (영문상호)"] \
        + ["기타시장안내(최대주주의의무보유관련)"] * 90 + ["상호변경안내"] * 130 + ["[기재정정]상호변경안내", "생산중단"] + ["정기주주총회결과"] * 5000
    asked = []

    def page(number):
        asked.append(number)
        return [{"title": title, "receipt_no": (number, place)} for place, title in enumerate(titles[100 * number - 100:100 * number])], -(-len(titles) // 100)

    for form, count in (("상호변경안내", 131), (short_name, 3)):
        asked.clear()
        found = old_names.rows_titled(form, page)
        assert len({row["receipt_no"] for row in found}) == len(found) == count
        assert len(set(asked)) < 15 and old_names.rows_titled(form, lambda number: ([], 0)) == []


def test_the_days_after_the_saved_listings_are_cut_into_quarters():
    assert old_names.quarters(date(2024, 3, 31)) == [(date(2024, 1, 1), date(2024, 3, 31))]
    spans = old_names.quarters(date(2026, 12, 22))
    assert len(spans) == 12 and spans[3:5] == [(date(2024, 10, 1), date(2024, 12, 31)), (date(2025, 1, 1), date(2025, 3, 31))]
    assert spans[-1] == (date(2026, 10, 1), date(2026, 12, 22))


def test_the_names_read_by_hand_are_in_the_collected_index():
    collected = json.loads(old_names.OLD_NAMES.read_text(encoding="utf-8"))
    for code, found in old_names.READ_BY_HAND.items():
        assert all(list(entry) in collected[code] for entry in found), code  # else run old_names.py again
