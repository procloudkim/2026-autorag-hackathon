"""Accept values a model points at only when rules can confirm them; the model never writes a value."""

from collections import Counter
from collections.abc import Sequence

import re

from riskgraph.domain.table_facts import EMPTY, Fact, RawCell, typed

AMOUNT_UNIT = re.compile(r"(원|주|%)$")


def offered(table: Sequence[Sequence[RawCell]]) -> dict[str, dict]:
    """Every cell under an ID with the grid rows and columns it covers (end exclusive), spans expanded."""
    cells, taken = {}, set()
    for row, raw in enumerate(table):
        column = 0
        for index, (text, rowspan, colspan) in enumerate(raw):
            while (row, column) in taken:
                column += 1
            taken.update((row + down, column + across) for down in range(rowspan) for across in range(colspan))
            cells[f"r{row}c{index}"] = {"text": text, "rows": (row, row + rowspan), "columns": (column, column + colspan)}
            column += colspan
    return cells


def _overlap(first: tuple[int, int], second: tuple[int, int]) -> bool:
    return first[0] < second[1] and second[0] < first[1]


def _is_amount(text: str) -> bool:
    """Amounts and dates cannot name another value; a bare row number or year (up to four digits) can."""
    plain = text.strip()
    bare = AMOUNT_UNIT.sub("", plain)
    return typed(bare, "")[:2] != (None, None) and not (plain.isdigit() and len(plain) <= 4)


def _header_band(cells: dict[str, dict], value: dict, claimed: Sequence[dict]) -> list[dict]:
    """The nearest run of name cells above the value in its columns.

    Going up from the value, other values are passed over until names begin; the names end where values
    begin again. Whatever lies above that belongs to another block stacked in the same table. A bare number
    counts as a name only when the proposal claims it as one (a year or a round heading a column)."""
    above = sorted((cell for cell in cells.values()
                    if _overlap(cell["columns"], value["columns"]) and cell["rows"][1] <= value["rows"][0]),
                   key=lambda cell: -cell["rows"][0])
    band = []
    for cell in above:
        number_or_day = typed(cell["text"], "")[:2] != (None, None)
        if cell["text"].strip() in EMPTY or (number_or_day and cell not in claimed):
            if band:
                break
        else:
            band.append(cell)
    return band


def accepted(table: Sequence[Sequence[RawCell]], number: int, unread: Sequence[int],
             proposals: Sequence[dict]) -> tuple[list[Fact], dict[str, int]]:
    """Facts for the proposals every rule confirms, and how many each rule turned away."""
    cells, facts, rejected, seen = offered(table), [], Counter(), set()
    order = lambda label: (label["rows"][0], label["columns"][0])  # noqa: E731
    join = lambda found: " / ".join(label["text"] for label in sorted(found, key=order)) or None  # noqa: E731
    for proposal in proposals:
        value = cells.get(proposal.get("value"))
        labels = [cells.get(label) for label in proposal.get("labels", [])]
        if value is None or None in labels:
            rejected["unknown_cell"] += 1
            continue
        in_row = [cell for cell in cells.values() if _overlap(cell["rows"], value["rows"]) and cell["columns"][1] <= value["columns"][0]]
        left = [label for label in labels if label in in_row]
        band = _header_band(cells, value, labels)
        above = [label for label in labels if label in band]
        names = " ".join(label["text"] for label in above + left)
        if value["rows"][0] not in unread:
            reason = "row_already_read"
        elif typed(value["text"], names)[:2] == (None, None):
            reason = "not_a_number_or_day"
        elif not labels:
            reason = "no_label"
        elif len(left) + len(above) != len(labels):
            reason = "label_not_aligned"
        elif any(_is_amount(label["text"]) for label in labels):
            reason = "label_is_a_value"
        elif not in_row and any(cell is not value and _overlap(cell["rows"], value["rows"]) for cell in cells.values()):
            reason = "row_label_not_a_value"  # the leading cell of a row with other cells names the row
        elif proposal["value"] in seen:
            reason = "duplicate"
        else:
            seen.add(proposal["value"])
            # A row the model named only by its column is still told apart by the cell that starts the row.
            starts = sorted((cell for cell in in_row if cell["text"].strip() not in EMPTY), key=order)[:1]
            facts.append(Fact(number, value["rows"][0], (), join(left or starts), join(above), value["text"],
                              *typed(value["text"], names)))
            continue
        rejected[reason] += 1
    return facts, dict(rejected)
