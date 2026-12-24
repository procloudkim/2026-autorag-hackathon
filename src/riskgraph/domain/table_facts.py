"""Read a filing table into typed facts, so numbers are stored once and looked up instead of searched for."""

import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from hashlib import sha256
from typing import Iterable, Sequence

RawCell = tuple[str, int, int]  # text, rowspan, colspan

# Commas must group by three: a mistyped amount such as 30,1000,000,000 stays text instead of becoming a number.
NUMBER = re.compile(r"^(\d{1,3}(,\d{3})+|\d+)(\.\d+)?$")
DAY = re.compile(r"^(\d{4})\s*[-.년]\s*(\d{1,2})\s*[-.월]\s*(\d{1,2})\s*[.일]?$")
WRITTEN_DAY = re.compile(r"(?<!\d)((?:19|20)\d\d)\s*[-.년]\s*(\d{1,2})\s*[-.월]\s*(\d{1,2})(?!\d)")
UNIT = re.compile(r"\((원|주|%|명|백만원|천원|억원|건|개|배|회)\)")
NUMBERING = re.compile(r"^\s*(?:\d{1,2}(?:-\d{1,2})?|[가-하])\s*[.)]\s*|^[-\s※*]+")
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


def days_after(text: str, cutoff: str) -> list[str]:
    """Days written in a quote that had not come yet on the cutoff day, so what it says of them is a plan."""
    days = set()
    for year, month, day in WRITTEN_DAY.findall(text):
        try:
            days.add(date(int(year), int(month), int(day)).isoformat())
        except ValueError:
            continue
    return sorted(day for day in days if day > cutoff)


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
        elif not any(_is_value(text) for text in own) and len(set(own[1:])) > 1:  # columns that all say the same are no names
            header = (path, own)
            yield row, []
        elif _pairs(own):
            yield row, labelled(row, path, own)
        else:
            yield row, None


def read_table(table: Sequence[Sequence[RawCell]], number: int = 0) -> list[Fact]:
    return [fact for _, facts in _read(table, number) for fact in facts or []]


def names_elsewhere(table: Sequence[Sequence[RawCell]]) -> dict[int, tuple[str, ...]]:
    """Per row, what its values are called where another row says it: the column header and a group cell further up."""
    names: dict[int, dict[str, None]] = {}
    for fact in read_table(table):
        written = "".join("".join(text for text, _, _ in table[fact.row]).split())
        names.setdefault(fact.row, {}).update((label, None) for label in (*fact.path, fact.column or "") if "".join(label.split()) not in written)
    return {row: tuple(found) for row, found in names.items() if found}


def plain_name(name: str) -> str:
    """An item as a question would say it: without its number, what stands in brackets, and spaces."""
    return "".join(re.sub(r"\([^)]*\)", "", NUMBERING.sub("", name)).split()).strip("[]【】<>-ㆍ·※*")


def item_names(table: Sequence[Sequence[RawCell]]) -> dict[int, set[str]]:
    """Per row, the items whose values it states."""
    names: dict[int, set[str]] = {}
    for fact in read_table(table):
        name = plain_name(fact.key or "".join(fact.path[-1:]))
        if len(re.findall("[가-힣A-Za-z]", name)) > 1:
            names.setdefault(fact.row, set()).add(name)
    return names


def unread_rows(table: Sequence[Sequence[RawCell]]) -> list[int]:
    """Rows with values that fit no known shape: the honest denominator for coverage."""
    return [row for row, facts in _read(table, 0) if facts is None]


def check_total(label: str, row: int, reported: Decimal, parts: Sequence[tuple[int, Decimal | None]]) -> tuple[Decimal | None, str | None]:
    """Only a complete column between its header and the total establishes a sum."""
    numbers = [n for _, n in parts if n is not None]
    if not numbers or len(numbers) != len(parts) or sorted(i for i, _ in parts) != list(range(1, row)):
        return None, f"{label}: 모든 행을 한 번씩 확인할 수 없어 합산을 유보합니다."
    allowed = Decimal("0.01") * len(numbers) if "비율" in label or "%" in label else 0
    calculated = sum(numbers)
    if abs(calculated - reported) > allowed:
        return calculated, f"{label}: 행의 합 {calculated}, 기재 {reported}"
    return calculated, None


def sum_failures(facts: Sequence[Fact]) -> list[tuple[str, str]]:
    """(item path, what differs) where a written total is not the sum of its column; ratios may differ by rounding."""
    failures = []
    for total in facts:
        label = TOTAL.match(total.path[-1]) if total.path and total.key is None else None
        if not label or total.number is None:
            continue
        rows = [(fact.row, fact.number) for fact in facts if fact.table == total.table and fact.key is not None
                and fact.path == total.path[:-1] and "".join(fact.column.split()) == "".join(label[1].split())]
        if not rows:
            continue
        _, note = check_total(total.path[-1], total.row, total.number, rows)
        if note:
            failures.append((" > ".join(total.path), note))
    return failures


def correction_text_matches(stated: str, body: str) -> bool:
    """A correction may quote an excerpt. A placeholder must match the whole cell."""
    # The HTML parser leaves DART's &cr; line break as &cr in extracted cells.
    stated, body = (re.sub(r"\s+|&cr(?![a-zA-Z]);?", "", text) for text in (stated, body))
    return stated == body if stated in EMPTY else stated in body


def correction_matches(stated: str, body: str) -> bool:
    number, day, _ = typed(stated, "")
    if number is not None or day is not None:
        return (number, day) == typed(body, "")[:2]
    return correction_text_matches(stated, body)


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
        if not correction_matches(fact.text, stated[0].text):
            failures.append((" > ".join(stated[0].path), f"{fact.key}: 정정후 '{fact.text}', 본문 '{stated[0].text}'"))
    return failures


PERSONAL_LABEL = ("생년월일", "출생", "주민등록", "주소", "소재지", "연락처", "전화", "이메일", "권유자")
PERSONAL_VALUE = re.compile(r"\d{6}\s*-\s*[1-4]\d{6}|0\d{1,2}\s*[-)]\s*\d{3,4}\s*-\s*\d{4}")  # resident number, phone


def personal(label: str, value: str = "") -> bool:
    """What can identify or reach a person (birth date, address, contact, resident number) is never stored.

    Labels are compared without spaces because forms write them spaced out. Company addresses and phones are
    dropped along with personal ones: nothing here needs them."""
    return any(word in "".join(label.split()) for word in PERSONAL_LABEL) or bool(PERSONAL_VALUE.search(value))


BIRTH_DATE = re.compile(r"(?<![\d,.~-])\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?![\d,.~-])"
                        r"|(?<!\d)19[2-9]\d\s?[-./년]\s?(?:0?[1-9]|1[0-2])(?!\d)")
PLAINTIFF = re.compile(r"(?<![가-힣])[가-힣]{3} 외 \d")  # a lawsuit table names people as "홍길동 외 3명"
PLAINTIFF_COLUMN = re.compile(r"(?<![가-힣])원\s?고(?![가-힣])")
MIXED_COLUMN = "생년월일 또는 사업자등록번호"  # the title of a column that also holds companies; it is no one's birth date
COMPANY_NUMBER = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{5}(?!\d)")


def mentions_person(passage: str) -> bool:
    """The same rule for running text, where a table row carries a bare birth date below its 생년월일 column.

    Labels are compared word by word: '주주 소유' without its space would read as '주소'. A label spaced out
    letter by letter ('주 소') is joined first."""
    passage = passage.replace(MIXED_COLUMN, "")
    joined = re.sub(r"(?<![가-힣])([가-힣]) (?=[가-힣](?![가-힣]))", r"\1", passage)
    return bool(BIRTH_DATE.search(passage) or PLAINTIFF.search(passage)) or any(
        personal(word, passage) or "담당자" in word for word in joined.split())


def masked(quote: str) -> str:
    """The quote as a screen shows it: birth dates, resident and phone numbers as asterisks, so that its length stays."""
    for pattern in (BIRTH_DATE, PERSONAL_VALUE):
        quote = pattern.sub(lambda found: re.sub(r"\d", "*", found.group()), quote)
    return quote


def row_about_person(names: Iterable[str], row: str) -> bool:
    """Below the mixed column, a row that has no company's number has a birth date there, however it is written."""
    return any(MIXED_COLUMN in name for name in names) and not COMPANY_NUMBER.search(row)


def tables_about_people(rows: Iterable[tuple[int, str]]) -> set[int]:
    """Tables no row of which may be sent to a model, from (table, row text) pairs in reading order.

    A table that opens with a person's details is about that person to its last row, and a lawsuit table
    lists its plaintiffs by name alone."""
    about, seen = set(), set()
    for table, text in rows:
        if PLAINTIFF_COLUMN.search(text) or table not in seen and mentions_person(text):
            about.add(table)
        seen.add(table)
    return about


def correction_notes(text: str) -> dict[str, dict]:
    """Link only unique, bounded numbered notes. A table's own '참조' marker is not the note."""
    markers = list(re.finditer(r"<(정정[전후])\s*(\d+)\.>(?!\s*참조)", text))
    counts = Counter(m.groups() for m in markers)
    notes = {}
    digest = sha256(text.encode()).hexdigest() if markers else None
    for marker, following in zip(markers, markers[1:]):
        part = text[marker.end():following.start()]
        value = part.strip()
        if counts[marker.groups()] != 1 or not value or "@" in value or personal(value, value):
            continue
        start = marker.end() + part.index(value)
        notes[f"<{marker[1]}{marker[2]}.>참조"] = {"text": value, "start_pos": start, "end_pos": start + len(value),
                                                  "body_sha256": digest}
    return notes
