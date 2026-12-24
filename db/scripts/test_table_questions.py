from dataclasses import replace

import table_questions
from riskgraph.application.analysis import Evidence

PAGE = """<p>금전대여 결정</p>
<table><tr><td rowspan='2'>2. 금전대여 내역</td><td>대여금액(원)</td><td>9,000,000,000</td></tr><tr><td>이율(%)</td><td>5.0</td></tr></table>
<table><tr><th>연번</th><th>계약 상대방</th><th>계약체결일</th></tr><tr><td>1</td><td>농협은행</td><td>2023.05.10</td></tr></table>
<table><tr><th>성명</th><th>생년월일</th><th>주식 수</th></tr><tr><td>홍길동</td><td>1980-01-01</td><td>10,000</td></tr></table>"""


def test_questions_come_from_rows_with_a_number_or_a_day_and_never_from_tables_about_people():
    rows = table_questions.table_rows_with_values(PAGE.encode())
    assert [(row["names"], row["label"], row["value"], row["day"]) for row in rows] == [
        ("금전대여 내역 대여금액", "대여금액(원)", "9,000,000,000", False),
        ("1 계약체결일", "1", "2023.05.10", True)]  # 5.0 is too short to be told from other numbers


def test_every_other_question_leaves_out_the_name_of_the_filing():
    rows = [{"names": "이율", "day": False}, {"names": "납입일", "day": True}]
    assert [table_questions.wording(row, "금전대여 결정", number) for number, row in enumerate(rows)] == [
        "금전대여 결정에서 이율은 얼마인가요?", "납입일은 언제인가요?"]


def test_a_passage_counts_only_with_the_label_and_the_value_from_the_same_filing():
    item = {"document_id": "d1", "label": "대여금액(원)", "value": "9,000,000,000"}
    passage = Evidence("e1", "d1", "금전대여 결정", "2023-08-10", "https://example.org", "본문", "대여금액 (원) 9,000,000,000", {}, "risk")
    assert table_questions.holds(item, [passage])
    assert not table_questions.holds(item, [replace(passage, document_id="d2"), replace(passage, quote="9,000,000,000"), replace(passage, quote="대여금액(원) 900")])
