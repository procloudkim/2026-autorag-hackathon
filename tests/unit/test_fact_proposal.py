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
