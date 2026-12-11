from riskgraph.application.fact_lookup import answer, as_of


def stored(document_id, form, value, base_form=None):
    return {"document_id": document_id, "form": form, "base_form": base_form or form, "value_text": value}


def port(rows):
    calls = []

    def read(**arguments):
        calls.append(arguments)
        return rows

    return read, calls


def test_a_state_form_answers_from_its_newest_report_only_even_when_that_is_a_correction():
    newest_first = [stored("B", "[기재정정]주식등의대량보유상황보고서(일반)", "13,256,667", "주식등의대량보유상황보고서(일반)"),
                    stored("A", "주식등의대량보유상황보고서(일반)", "12,791,667")]
    read, calls = port(newest_first)
    assert [fact["value_text"] for fact in as_of(read, "가나", "합계(주식등의 수)", "2023-08-31")] == ["13,256,667"]
    assert calls == [{"company": "가나", "item": "합계(주식등의 수)", "day": "2023-08-31", "form": None, "row_key": None, "column": None}]


def test_an_event_form_answers_with_every_standing_filing():
    read, _ = port([stored("B", "타인에대한채무보증결정", "20"), stored("A", "타인에대한채무보증결정", "10")])
    assert [fact["value_text"] for fact in as_of(read, "가나", "자기자본대비(%)", "2023-08-31")] == ["20", "10"]


def test_nothing_public_yet_is_an_empty_answer():
    assert as_of(port([])[0], "가나", "자기자본대비(%)", "2019-01-01") == []


def test_a_question_is_connected_within_the_catalog_and_values_come_from_the_store():
    entry = {"base_form": "타인에대한채무보증결정", "item_path": "4. 채무보증내역 > 채무보증금액(원)", "row_key": None, "column_name": None}
    catalog, asked = port([entry])
    facts, looked = port([stored("A", "타인에대한채무보증결정", "360,000,000,000")])
    found = answer(catalog, facts, "가나", "가나의 채무보증금액은 얼마인가요?", "2023-08-31")
    assert found == [(entry, facts())] and asked == [{"company": "가나", "day": "2023-08-31"}]
    assert looked[0]["item"] == entry["item_path"] and looked[0]["form"] == entry["base_form"]
    assert answer(catalog, facts, "가나", "오늘 날씨", "2023-08-31") == []


def test_a_chooser_picks_one_item_from_a_wider_shortlist_and_may_decline():
    entries = [{"base_form": "타인에대한채무보증결정", "item_path": f"4. 채무보증내역 > 채무보증금액 {n}", "row_key": None, "column_name": None}
               for n in range(5)]
    catalog, _ = port(entries)
    facts, looked = port([stored("A", "타인에대한채무보증결정", "360")])
    offered = []

    def second(question, candidates):
        offered.append((question, len(candidates)))
        return 1

    found = answer(catalog, facts, "가나", "채무보증금액은?", "2023-08-31", choose=second)
    assert offered == [("채무보증금액은?", 5)] and len(found) == 1 and looked[0]["item"] == found[0][0]["item_path"]
    assert answer(catalog, facts, "가나", "채무보증금액은?", "2023-08-31", choose=lambda question, candidates: None) == []
