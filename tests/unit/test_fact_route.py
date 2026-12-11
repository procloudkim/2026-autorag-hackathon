from riskgraph.domain.fact_route import route


def entry(item, row_key=None, column=None, form="타인에대한채무보증결정"):
    return {"base_form": form, "item_path": item, "row_key": row_key, "column_name": column}


ENTRIES = [entry("2. 채권자"), entry("4. 채무보증내역 > 채무보증금액(원)"), entry("4. 채무보증내역 > 자기자본대비(%)"),
           entry("", "1", "주식등의 수", form="주식등의대량보유상황보고서(일반)")]


def test_the_item_sharing_the_most_wording_with_the_question_comes_first():
    assert route("가나의 채무보증금액은 얼마인가요?", ENTRIES)[0] == ENTRIES[1]
    assert route("대량보유상황보고서 1번 계약의 주식등의 수", ENTRIES)[0] == ENTRIES[3]


def test_only_the_best_few_candidates_are_offered():
    assert len(route("채무보증", ENTRIES, top=2)) == 2


def test_a_question_sharing_no_wording_with_any_item_is_left_unanswered():
    assert route("오늘 날씨", ENTRIES) == []
