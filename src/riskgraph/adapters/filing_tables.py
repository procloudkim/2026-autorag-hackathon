"""The tables of a filing page: where each row stands in the page text, its cells, and the title above."""

import re

HEADING = re.compile(r"\s(?=(?:\d{1,2}|[가-하])[.)]\s|\(\d{1,2}\)\s|[<\[【※])")


def table_rows(soup) -> list[tuple[int, int, object]]:
    """(start, end, row) of each table row in the page text, which is the same strings joined by single spaces."""
    from bs4 import CData, NavigableString

    rows, position = {}, 0
    for string in soup.find_all(string=True):
        words = " ".join(string.split()) if type(string) in (NavigableString, CData) else ""  # get_text leaves comments out
        if not words:
            continue
        row = string.find_parent("tr")
        if row is not None:
            start, _, _ = rows.get(id(row), (position, 0, row))
            rows[id(row)] = start, position + len(words), row
        position += len(words) + 1
    return list(rows.values())


def title_above(text: str) -> str:
    """The heading that a table stands under: the last numbered or bracketed one in the text before it, unless a paragraph follows it."""
    parts = HEADING.split(f" {text.strip()}")
    return parts[-1] if len(parts) > 1 and len(parts[-1]) <= 80 else ""


def table_cells(table) -> list[tuple[object, list[tuple[str, int, int]]]]:
    """Each row with its cells as (text, rowspan, colspan); a table inside a cell is read on its own."""
    rows = [(row, [(" ".join(cell.get_text(" ").split()), int(cell.get("rowspan") or 1), int(cell.get("colspan") or 1))
                   for cell in row.find_all(["td", "th", "tu", "te"], recursive=False)])
            for row in table.find_all("tr") if row.find_parent("table") is table]
    return [(row, cells) for row, cells in rows if cells]
