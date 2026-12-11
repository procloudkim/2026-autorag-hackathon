"""Accept values a model points at only when rules can confirm them; the model never writes a value."""

from collections import Counter
from collections.abc import Sequence

from riskgraph.domain.table_facts import Fact, RawCell, typed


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


def _is_value(text: str) -> bool:
    """Amounts and dates cannot name another value; a bare row number or year (up to four digits) can."""
    return typed(text, "")[:2] != (None, None) and not (text.strip().isdigit() and len(text.strip()) <= 4)


def accepted(table: Sequence[Sequence[RawCell]], number: int, unread: Sequence[int],
             proposals: Sequence[dict]) -> tuple[list[Fact], dict[str, int]]:
    """Facts for the proposals every rule confirms, and how many each rule turned away."""
    cells, facts, rejected, seen = offered(table), [], Counter(), set()
    for proposal in proposals:
        value = cells.get(proposal.get("value"))
        labels = [cells.get(label) for label in proposal.get("labels", [])]
        left = [label for label in labels if label and _overlap(label["rows"], value["rows"])
                and label["columns"][1] <= value["columns"][0]] if value else []
        above = [label for label in labels if label and _overlap(label["columns"], value["columns"])
                 and label["rows"][1] <= value["rows"][0]] if value else []
        names = " ".join(label["text"] for label in above + left)
        if value is None or None in labels:
            reason = "unknown_cell"
        elif value["rows"][0] not in unread:
            reason = "row_already_read"
        elif typed(value["text"], names)[:2] == (None, None):
            reason = "not_a_number_or_day"
        elif not labels:
            reason = "no_label"
        elif len(left) + len(above) != len(labels):
            reason = "label_not_aligned"
        elif any(_is_value(label["text"]) for label in labels):
            reason = "label_is_a_value"
        elif proposal["value"] in seen:
            reason = "duplicate"
        else:
            seen.add(proposal["value"])
            order = lambda label: (label["rows"][0], label["columns"][0])  # noqa: E731
            join = lambda found: " / ".join(label["text"] for label in sorted(found, key=order)) or None  # noqa: E731
            facts.append(Fact(number, value["rows"][0], (), join(left), join(above), value["text"], *typed(value["text"], names)))
            continue
        rejected[reason] += 1
    return facts, dict(rejected)
