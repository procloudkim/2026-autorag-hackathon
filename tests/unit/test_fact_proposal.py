from decimal import Decimal

from riskgraph.domain.fact_proposal import accepted, offered

# Two header rows the table reader cannot pair with values by itself.
TABLE = [
    [("구분", 2, 1), ("당기", 1, 2)],
    [("금액(원)", 1, 1), ("비율(%)", 1, 1)],
    [("매출", 1, 1), ("1,200", 1, 1), ("60.0", 1, 1)],
    [("기타", 1, 1), ("-", 1, 1), ("설명", 1, 1)],
]
UNREAD = [2, 3]


def test_cells_are_offered_with_ids_and_grid_positions():
    cells = offered(TABLE)
    assert cells["r1c0"] == {"text": "금액(원)", "rows": (1, 2), "columns": (1, 2)}
    assert cells["r0c1"]["columns"] == (1, 3) and cells["r2c2"]["text"] == "60.0"


def test_a_proposal_pointing_at_a_value_and_its_aligned_labels_becomes_a_fact():
    facts, rejected = accepted(TABLE, 7, UNREAD, [{"value": "r2c1", "labels": ["r2c0", "r0c1", "r1c0"]}])
    assert rejected == {}
    fact = facts[0]
    assert (fact.table, fact.row, fact.key, fact.column, fact.text) == (7, 2, "매출", "당기 / 금액(원)", "1,200")
    assert fact.number == Decimal("1200") and fact.unit == "원"


def test_proposals_that_break_a_rule_are_counted_and_never_stored():
    proposals = [
        {"value": "r9c9", "labels": ["r2c0"]},                    # no such cell
        {"value": "r1c0", "labels": ["r0c0"]},                    # not in a row the reader left unread
        {"value": "r3c2", "labels": ["r3c0"]},                    # text, not a number or a day
        {"value": "r2c1", "labels": []},                          # nothing names the value
        {"value": "r2c1", "labels": ["r1c1"]},                    # header of another column
        {"value": "r2c2", "labels": ["r2c1"]},                    # a number offered as a label
        {"value": "r2c2", "labels": ["r2c0", "r1c1"]},
        {"value": "r2c2", "labels": ["r2c0", "r1c1"]},            # same value twice
    ]
    facts, rejected = accepted(TABLE, 0, UNREAD, proposals)
    assert [(fact.key, fact.column, fact.text) for fact in facts] == [("매출", "비율(%)", "60.0")]
    assert rejected == {"unknown_cell": 1, "row_already_read": 1, "not_a_number_or_day": 1, "no_label": 1,
                        "label_not_aligned": 1, "label_is_a_value": 1, "duplicate": 1}


def test_a_row_number_or_a_year_may_name_a_value():
    table = [[("회차", 1, 1), ("2023", 1, 1)], [("1", 1, 1), ("1,200", 1, 1)]]
    facts, rejected = accepted(table, 0, [1], [{"value": "r1c1", "labels": ["r1c0", "r0c1"]}])
    assert rejected == {} and (facts[0].key, facts[0].column) == ("1", "2023")


def test_a_header_from_another_block_stacked_above_does_not_name_the_value():
    stacked = [[("구분", 1, 1), ("전기 금액", 1, 1)], [("매출", 1, 1), ("900", 1, 1)],
               [("구분", 1, 1), ("당기 금액", 1, 1)], [("매출", 1, 1), ("1,200", 1, 1)]]
    facts, rejected = accepted(stacked, 0, [3], [{"value": "r3c1", "labels": ["r3c0", "r0c1"]}, {"value": "r3c1", "labels": ["r3c0", "r2c1"]}])
    assert rejected == {"label_not_aligned": 1} and [(fact.key, fact.column) for fact in facts] == [("매출", "당기 금액")]


def test_an_amount_written_with_its_unit_cannot_name_a_value():
    table = [[("구분", 1, 1), ("금액", 1, 1), ("단가", 1, 1)], [("매출", 1, 1), ("1,000원", 1, 1), ("5,000", 1, 1)]]
    assert accepted(table, 0, [1], [{"value": "r1c2", "labels": ["r1c1", "r0c2"]}])[1] == {"label_is_a_value": 1}


def test_a_row_named_only_by_its_column_takes_the_cell_that_starts_the_row():
    table = [[("조기상환일", 1, 1), ("조기상환율", 1, 1)], [("2025-01-12", 1, 1), ("104.5", 1, 1)]]
    facts, _ = accepted(table, 0, [1], [{"value": "r1c1", "labels": ["r0c1"]}])
    assert (facts[0].key, facts[0].column) == ("2025-01-12", "조기상환율")


def test_the_cell_that_starts_a_row_is_its_name_and_is_not_stored_as_a_value():
    table = [[("조기상환일", 1, 1), ("조기상환율", 1, 1)], [("2025-01-12", 1, 1), ("104.5", 1, 1)]]
    facts, rejected = accepted(table, 0, [1], [{"value": "r1c0", "labels": ["r0c0"]}, {"value": "r1c1", "labels": ["r0c1"]}])
    assert rejected == {"row_label_not_a_value": 1} and [fact.text for fact in facts] == ["104.5"]
    single = [[("기준일", 1, 1)], [("2023-08-31", 1, 1)]]   # a one-column table has no row names: the value stays
    assert accepted(single, 0, [1], [{"value": "r1c0", "labels": ["r0c0"]}])[1] == {}
