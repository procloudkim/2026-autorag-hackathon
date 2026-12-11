"""Read a filing table into typed facts, so numbers are stored once and looked up instead of searched for."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import re
from typing import Sequence

RawCell = tuple[str, int, int]  # text, rowspan, colspan

# Commas must group by three: a mistyped amount such as 30,1000,000,000 stays text instead of becoming a number.
NUMBER = re.compile(r"^(\d{1,3}(,\d{3})+|\d+)(\.\d+)?$")
DAY = re.compile(r"^(\d{4})\s*[-.년]\s*(\d{1,2})\s*[-.월]\s*(\d{1,2})\s*[.일]?$")
UNIT = re.compile(r"\((원|주|%|명|백만원|천원|억원|건|개|배|회)\)")
TOTAL = re.compile(r"^(?:합계|총계)\((.+)\)$")
SUBTOTAL = re.compile(r"합계|총계|소계")
EMPTY = {"", "-"}


@dataclass(frozen=True)
class Fact:
    table: int
    row: int
    path: tuple[str, ...]  # labels from the outer group to the item itself
    key: str | None        # first cell of a value row under a header row
    column: str | None     # header of the column the value sits in
    text: str              # the value exactly as written
    number: Decimal | None
    day: str | None        # ISO date
    unit: str | None


def typed(text: str, label: str) -> tuple[Decimal | None, str | None, str | None]:
    """Number, ISO day and unit of one value; the unit is the bracketed suffix of its label."""
    units = UNIT.findall(label)
    unit = units[-1] if units else None
    value = text.strip()
    if value in EMPTY:
        return None, None, unit
    day = DAY.match(value)
    if day:
        try:
            return None, date(int(day[1]), int(day[2]), int(day[3])).isoformat(), unit
        except ValueError:
            return None, None, unit  # shaped like a date but not a real day
    # Financial statements write losses in brackets. shortcut: (1) to (99) are taken as list markers, so a
    # bracketed loss under 100 stays text; decide by column context if that ever matters.
    bracketed = value[0] == "(" and value[-1] == ")" and not (value[1:-1].isdigit() and len(value) < 5)
    negative = bracketed or value[0] in "△▲-"
    digits = value[1:-1] if bracketed else value[1:] if negative else value
    if digits.endswith("%"):
        digits, unit = digits[:-1], unit or "%"
    if not NUMBER.match(digits):
        return None, None, unit
    number = Decimal(digits.replace(",", ""))
    return -number if negative else number, None, unit


def _rows(table: Sequence[Sequence[RawCell]]):
    """Per row: labels of the groups that span it, then its own cells, left to right."""
    spanning = {}  # column -> [text, rows left]
    for cells in table:
        cells, column, groups, own = list(cells), 0, [], []
        while cells or column in spanning:
            if column in spanning:
                text, left = spanning[column]
                if not groups or groups[-1][0] != column - 1 or groups[-1][1] != text:
                    groups.append((column, text))
                else:
                    groups[-1] = (column, text)  # same wide cell continuing across columns
                spanning[column] = [text, left - 1]
                if left == 1:
                    del spanning[column]
                column += 1
                continue
            text, tall, wide = cells.pop(0)
            if tall > 1:
                groups.append((column + wide - 1, text))
                for offset in range(wide):
                    spanning[column + offset] = [text, tall - 1]
            else:
                own.append(text)
            column += wide
        yield tuple(text for _, text in groups), own


def _is_value(text: str) -> bool:
    number, day, _ = typed(text, "")
    return text.strip() in EMPTY or number is not None or day is not None


def _pairs(own: Sequence[str]) -> bool:
    """A row of alternating labels and values, such as 합계(주식등의 수) 13,256,667 합계(비율) 28.52."""
    even = len(own) - len(own) % 2
    return even >= 2 and all(not _is_value(own[i]) and _is_value(own[i + 1]) for i in range(0, even, 2))


def _read(table: Sequence[Sequence[RawCell]], number: int):
    """Facts per row; a header row yields none but is not unread, a row we cannot place yields None."""
    header = None  # (path, column names) of the nearest header row

    def fact(row, path, key, column, text):
        return Fact(number, row, path, key, column, text, *typed(text, column or path[-1]))

    def labelled(row, path, own):
        return [fact(row, path + (own[i],), None, None, own[i + 1]) for i in range(0, len(own) - len(own) % 2, 2)]

    for row, (path, own) in enumerate(_rows(table)):
        if len(own) < 2:
            yield row, []  # a section title or a lone note
        elif len(own) == 2:
            yield row, labelled(row, path, own)
        elif _pairs(own) and SUBTOTAL.search(own[0]):  # a total row never lines up with the header above it
            yield row, labelled(row, path, own)
        elif header and header[0] == path and len(header[1]) == len(own):
            yield row, [fact(row, path, own[0], column, text) for column, text in zip(header[1][1:], own[1:])]
        elif not any(_is_value(text) for text in own):
            header = (path, own)
            yield row, []
        elif _pairs(own):
            yield row, labelled(row, path, own)
        else:
            yield row, None


def read_table(table: Sequence[Sequence[RawCell]], number: int = 0) -> list[Fact]:
    return [fact for _, facts in _read(table, number) for fact in facts or []]


def unread_rows(table: Sequence[Sequence[RawCell]]) -> list[int]:
    """Rows with values that fit no known shape: the honest denominator for coverage."""
    return [row for row, facts in _read(table, 0) if facts is None]


def sum_failures(facts: Sequence[Fact]) -> list[tuple[str, str]]:
    """(item path, what differs) where a written total is not the sum of its column; ratios may differ by rounding."""
    failures = []
    for total in facts:
        label = TOTAL.match(total.path[-1]) if total.path and total.key is None else None
        if not label or total.number is None:
            continue
        rows = [fact.number for fact in facts if fact.table == total.table and fact.key is not None
                and fact.number is not None and "".join(fact.column.split()) == "".join(label[1].split())]
        if not rows:
            continue
        allowed = Decimal("0.01") * len(rows) if total.number != total.number.to_integral_value() else 0
        if abs(sum(rows) - total.number) > allowed:
            failures.append((" > ".join(total.path), f"{total.path[-1]}: 행의 합 {sum(rows)}, 기재 {total.number}"))
    return failures


def correction_failures(facts: Sequence[Fact]) -> list[tuple[str, str]]:
    """(item path, what differs) where the value under 정정후 is not the value the corrected form states."""
    squash = lambda text: "".join(text.split())  # noqa: E731
    body: dict[str, list[Fact]] = {}
    for fact in facts:
        if fact.key is None and fact.path:
            body.setdefault(squash(fact.path[-1]), []).append(fact)
    failures = []
    for fact in facts:
        stated = body.get(squash(fact.key or ""), [])
        if not fact.column or squash(fact.column) != "정정후" or len(stated) != 1:
            continue
        # typed values compare by value so notation does not matter; text may quote only the changed part
        agrees = ((fact.number, fact.day) == (stated[0].number, stated[0].day) if fact.number is not None or fact.day is not None
                  else squash(fact.text) in squash(stated[0].text))
        if not agrees:
            failures.append((" > ".join(stated[0].path), f"{fact.key}: 정정후 '{fact.text}', 본문 '{stated[0].text}'"))
    return failures


PERSONAL_LABEL = ("생년월일", "출생", "주민등록", "주소", "소재지", "연락처", "전화", "이메일", "권유자")
PERSONAL_VALUE = re.compile(r"\d{6}\s*-\s*[1-4]\d{6}|0\d{1,2}\s*[-)]\s*\d{3,4}\s*-\s*\d{4}")  # resident number, phone


def personal(label: str, value: str = "") -> bool:
    """What can identify or reach a person (birth date, address, contact, resident number) is never stored.

    Labels are compared without spaces because forms write them spaced out. Company addresses and phones are
    dropped along with personal ones: nothing here needs them."""
    return any(word in "".join(label.split()) for word in PERSONAL_LABEL) or bool(PERSONAL_VALUE.search(value))
