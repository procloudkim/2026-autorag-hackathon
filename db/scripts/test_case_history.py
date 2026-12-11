import case_history


def test_sizes_are_keyed_by_receipt_number_and_skip_cases_without_a_value():
    cases = [{"document_id": "DART-20230818800280", "measure": "자기자본대비(%)", "value": 3.52},
             {"document_id": "DART-20230818000999", "measure": None, "value": None}]
    assert case_history.sizes(cases) == {"20230818800280": "자기자본대비 3.52%"}
