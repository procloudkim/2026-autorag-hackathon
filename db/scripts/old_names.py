"""Collect the former names of every company in the public lookup from the filings themselves (ADR 4003.12).

    .venv/bin/python -B db/scripts/old_names.py --through 2026-12-22     # writes db/seed/company-old-names.json

OpenDART's list gives today's name even for an old filing, so a former name has to be read in a filing of its day. On KOSDAQ and
KONEX the company announces a new name in a 상호변경안내 and the exchange a new short name in a 기타시장안내. The main board has no such
form: there the name in the heading of the company's exchange filings is followed until it changes. A company that has left KOSDAQ
announces nothing, so its last filing there is read as well, and the list then gives it its full name, so that the short name it was
traded under counts as a former one. A company that filed nothing on an exchange since 2019 is followed on the covers of its reports
to DART. Every answer is kept in .scratch/old-names and only what is missing is asked for.
"""

import argparse
from collections import defaultdict
from datetime import date, timedelta
import functools
import http.client
import io
import json
from pathlib import Path
import re
import ssl
import sys
import time
from urllib.parse import urlencode
import xml.etree.ElementTree as ElementTree
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import bench_corpus  # noqa: E402
from case_financials import ask, rows_of  # noqa: E402
from case_sample import BACKFILL, COLLECTED, titles  # noqa: E402
from disclosure_index import HOST, filing_row, private_key  # noqa: E402
from fact_build import tables  # noqa: E402
from history_refresh import FIELDS, OLD_NAMES  # noqa: E402
from riskgraph.domain.disclosure_history import name_key, with_former_names  # noqa: E402
from riskgraph.domain.filing import base_form, corrected_day  # noqa: E402
from riskgraph.domain.table_facts import read_table  # noqa: E402

HISTORIES = ROOT / "deploy/history/data.json"
WORK = ROOT / ".scratch/old-names"
NOTICE, SHORT_NAME_NOTICE = "상호변경안내", "기타시장안내(약명및영문명)"
EXCHANGE_FILINGS, MARKET_NOTICES = "I001", "I003"  # 수시공시, what a company tells the exchange, and 시장조치/안내, what the exchange tells
REPORTS = "B"  # 주요사항보고, what a company reports to DART
MAIN_BOARD, KOSDAQ, DART = "8", "9", "0"  # how the receipt number goes on after the day, by who took the filing in
LISTED_FROM = date(2024, 1, 1)  # the saved listings end the day before
NO_SUCH_FILE = "014"  # OpenDART's status for a filing it lists but does not hand out
LETTERS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ&", "에이 비 씨 디 이 에프 지 에이치 아이 제이 케이 엘 엠 엔 오 피 큐 알 에스 티 유 브이 더블유 엑스 와이 제트 앤".split()))
WRITTEN_OUT = re.compile("|".join(name for name in LETTERS.values() if len(name) > 1)  # a guess: a name that only sounds so costs one reading
                         + f"|^[{''.join(name for name in LETTERS.values() if len(name) == 1)}]{{2}}")
NO_HEADING = re.compile("시장안내|거래정지|종목|상장폐지")  # the exchange's own notices that name a company in full, if at all
ON_THE_COVER = re.compile(r"귀중\s.{0,60}?회\s*사\s*명\s*:\s*(.{1,60}?)\s*대\s*표\s*이\s*사")
NO_NAME = re.compile(r"&cr;?|\(\s*구\s[^)]*\)")  # a line break of DART's editor, and a former name added in brackets
LEGAL_FORM = re.compile(r"\(\s*주\s*\)|㈜|주식\s*회사")
# Names no rule below finds, because the company gave no notice of the change: read by hand in the filing given.
READ_BY_HAND = {"018290": [("브이티지엠피", "2023-05-30", "20230530900590")],
                "067250": [("STX조선해양", "2021-07-15", "20210715000478")],
                "078940": [("일경산업개발", "2019-02-12", "20230922900585")]}
key = functools.cache(private_key)


def cleaned(name: str) -> str:
    """A company name without its legal form, the way the public lookup writes names."""
    return " ".join(LEGAL_FORM.sub(" ", name).split()).strip(" -")


def spelled(name: str) -> str:
    """A name with its Latin letters spelled out in Hangul, as full names write them: LG상사 and 엘지상사 are one name."""
    return "".join(LETTERS.get(letter, letter) for letter in name_key(name).upper())


def table_lines(archive: bytes) -> list[list[str]]:
    return [[text for text, *_ in line] for table in tables(archive) for line in table]


def name_of_the_day(archive: bytes) -> str:
    """The company's name as one filing writes it: on the cover of a report to DART, whose tag may still hold a name already given up,
    in the heading of an exchange filing, or in the first line where the exchange's own notices have no heading."""
    text, heading = bench_corpus.body_text(archive)
    named = cleaned(heading or next((line[1] for line in table_lines(archive) if line[0] == "1.대상종목"), ""))
    cover = ON_THE_COVER.search(text)
    written = cleaned(NO_NAME.sub(" ", cleaned(cover[1]))) if cover else ""
    return written if written and name_key(named) != spelled(written) else named  # of two spellings of one name the full one


def notice(row: dict, archive: bytes) -> dict | None:
    """What one 상호변경안내 says: the short name in its heading, the full Korean name before and after, and the day it corrects."""
    facts = [fact for table in tables(archive) for fact in read_table(table)]
    full = {fact.path[-2]: cleaned(fact.text) for fact in facts if len(fact.path) == 3 and fact.path[-1] == "국문"}
    short = bench_corpus.body_text(archive)[1]
    if not short or not {"가. 변경전", "나. 변경후"} <= set(full):
        return None
    return {**row, "short": cleaned(short), "before": full["가. 변경전"], "after": full["나. 변경후"],
            "corrects": corrected_day(facts, row["title"], row["published_at"])}


def given_up(notices: list[dict]) -> list[tuple[str, str, str]]:
    """(name, day, receipt number) of each name one company gave up, the full name only where it is not the short one again.

    A correction replaces what was announced since the day it names. A notice without a new Korean name gives up nothing:
    either only the English name changed, or a correction withdrew the change."""
    standing: list[dict] = []
    for found in sorted(notices, key=lambda found: found["receipt_no"]):
        if found["corrects"]:
            standing = [earlier for earlier in standing if earlier["published_at"] < found["corrects"]]
        standing.append(found)
    return [(name, found["published_at"], found["receipt_no"]) for found in standing
            if found["after"] and name_key(found["after"]) != name_key(found["before"])
            for name in ([found["short"]] if name_key(found["before"]) in ("", name_key(found["short"])) else [found["short"], found["before"]])]


def took_its_name_unannounced(current: str, notices: list[dict]) -> bool:
    """Whether a delisted company's present name is missing from its notices: a company that left the exchange announces nothing there."""
    announced = [found["after"] for found in sorted(notices, key=lambda found: found["receipt_no"]) if found["after"]]
    return "기업인수목적" not in current and spelled(current) != spelled("".join(announced[-1:]))


def short_name_replaced(row: dict, archive: bytes) -> list[tuple[str, str, str]] | None:
    """What the exchange's own notice about a short name says was replaced; nothing where only the English name changed, None if unreadable."""
    lines = table_lines(archive)
    if not any("변경대상" in line for line in lines):
        return None
    changes = [[cleaned(name) for name in line[line.index("한글약명") + 1:][:2]] for line in lines if "한글약명" in line]
    return [(before, row["published_at"], row["receipt_no"]) for before, after in changes if name_key(before) != name_key(after)]


def names_before(filings: list[dict], current: str, name_in, saved=lambda filing: False) -> list[tuple[str, str, str]]:
    """(name, day of the last filing under it, receipt number) of each former name in a company's filings, in every spelling met.

    Found by halving between the filings that are already saved, so that a company that kept its name costs one reading: two
    filings under one name are taken to have no other name between them. A filing whose name cannot be read counts as the next one."""
    filings, written = sorted(filings, key=lambda filing: filing["receipt_no"]), {}

    @functools.cache
    def name(place: int) -> str:
        if place == len(filings):
            return current
        found = name_in(filings[place])
        if found:
            written[place] = found
        return found or name(place + 1)

    cuts = [0, *(place for place, filing in enumerate(filings) if place and saved(filing)), len(filings)]
    last, spans = [], list(zip(cuts, cuts[1:]))
    while spans:
        low, high = spans.pop()
        if spelled(name(low)) == spelled(name(high)):
            continue
        if high - low == 1:
            last.append(low)
        else:
            middle = (low + high) // 2
            spans += [(low, middle), (middle, high)]
    return list({(end, name_key(found)): (found, filings[end]["published_at"], filings[place]["receipt_no"])
                 for end in sorted(last) for place, found in sorted(written.items()) if spelled(found) == spelled(name(end))}.values())


def followed(filings: list[dict], reports: list[dict], current: str, left: bool, name_in, saved=lambda filing: False) -> list[tuple[str, str, str]]:
    """The former names in a company's filings, each with its full name where Latin letters make that read differently.

    The list writes the name of a company that has left the exchange in full, so a short name that only begins it is no former name."""
    found, since = [], ""
    for name, day, receipt in names_before(filings, current, name_in, saved):
        if left and name_key(current).startswith(name_key(name)):
            continue
        found.append((name, day, receipt))
        under_it = [report for report in reports if since < report["published_at"] <= day]  # DART's own forms carry the full name
        if under_it and re.search("[A-Z&]", name) and name_key(name_in(under_it[-1])) not in ("", name_key(name)):
            found.append((name_in(under_it[-1]), day, under_it[-1]["receipt_no"]))
        since = day
    return found


def last_traded_as(filings: list[dict], current: str, name_in, saved=lambda filing: False, later=lambda: []) -> list[tuple[str, str, str]]:
    """The short name of a company that has left the exchange, where its full name writes the letters out: SK렌터카, now 에스케이렌터카.

    It is read in the heading of one filing, an already saved one if there is any. The day is that of the last filing, and the later
    listing is asked for it unless the company left before or the exchange told of the last trading days."""
    headed = [filing for filing in filings if not NO_HEADING.search(filing["title"])]
    if not headed or "기업인수목적" in current or not WRITTEN_OUT.search(current):
        return []
    read = next(filter(saved, reversed(headed)), headed[-1])
    short = name_in(read)
    if spelled(short) != spelled(current) or name_key(short) == name_key(current):
        return []
    if filings[-1]["published_at"] >= str(LISTED_FROM - timedelta(days=31)) and "정리매매" not in filings[-1]["title"]:
        filings = filings + later()
    return [(short, max(filing["published_at"] for filing in filings), read["receipt_no"])]


def rows_titled(form: str, page) -> list[dict]:
    """The rows of one form in a listing sorted by form, the nearest OpenDART comes to a search by title: halve to its first page, then read on.

    The list sorts by the form alone; the filer's own words follow it after a space."""
    form_of = lambda row: base_form(row["title"]).split(" ")[0]  # noqa: E731
    pages = page(1)[1]
    low, high = 1, pages
    while low < high:
        middle = (low + high) // 2
        if form_of(page(middle)[0][-1]) < form:
            low = middle + 1
        else:
            high = middle
    found = []
    for number in range(low, pages + 1):
        rows = page(number)[0]
        found += [row for row in rows if form_of(row) == form]
        if form_of(rows[-1]) > form:
            break
    return found


def page_rows(path: Path) -> tuple[list[dict], int]:
    """One saved page of the filing list as rows, and how many pages the listing has."""
    answer = json.loads(path.read_text(encoding="utf-8"))
    return [dict(zip(FIELDS, row)) for item in rows_of(answer) if (row := filing_row(item, item["corp_cls"]))], int(answer.get("total_page", 0))


def listed(name: str, **question: str) -> tuple[list[dict], int]:
    """One page of the filing list, asked for once."""
    path = WORK / "lists" / f"{name}.json"
    if not path.is_file():
        answer = ask(key(), "list", page_count="100", **question)
        rows_of(answer)  # a refusal stops the run here, before it is saved
        path.write_text(json.dumps(answer, ensure_ascii=False), encoding="utf-8")
        time.sleep(0.3)
    return page_rows(path)


def quarters(through: date) -> list[tuple[date, date]]:
    """The days after the saved listings, a quarter at a time: without a company the list answers at most three months a call."""
    starts = [date(year, month, 1) for year in range(LISTED_FROM.year, through.year + 1) for month in (1, 4, 7, 10)]
    ends = [start - timedelta(days=1) for start in starts[1:]] + [date(through.year, 12, 31)]
    return [(start, min(end, through)) for start, end in zip(starts, ends) if start <= through]


def later_notices(through: date) -> list[dict]:
    """The notices of a new name or a new short name after the saved listings."""
    found = []
    for start, end in quarters(through):
        for form, kind in ((NOTICE, EXCHANGE_FILINGS), (SHORT_NAME_NOTICE, MARKET_NOTICES)):
            span = {"bgn_de": f"{start:%Y%m%d}", "end_de": f"{end:%Y%m%d}", "sort": "rpt", "sort_mth": "asc", "pblntf_detail_ty": kind}
            found += rows_titled(form, functools.cache(lambda number: listed(f"{start}_{end}-{kind}-{number}", **span, page_no=str(number))))
    return found


def later_filings(corp_code: str, through: date, board: str) -> list[dict]:
    """One company's exchange filings, or its reports to DART, after the saved listings."""
    kind, mark = ({"pblntf_ty": REPORTS}, REPORTS) if board == DART else ({"pblntf_detail_ty": EXCHANGE_FILINGS}, "")
    found, number, pages = [], 1, 1
    while number <= pages:
        rows, pages = listed(f"{corp_code}_{through}-{mark}{number}", corp_code=corp_code, bgn_de=f"{LISTED_FROM:%Y%m%d}", end_de=f"{through:%Y%m%d}",
                             **kind, page_no=str(number))
        found, number = found + rows, number + 1
    return found


def dart_companies() -> dict[str, tuple[str, str]]:
    """DART's code and today's name for each stock code, from the list of companies OpenDART hands out as one file."""
    path = WORK / "companies.zip"
    if not path.is_file():
        connection = http.client.HTTPSConnection(HOST, timeout=60, context=ssl.create_default_context())
        try:
            connection.request("GET", "/api/corpCode.xml?" + urlencode({"crtfc_key": key()}), headers={"User-Agent": "Mozilla/5.0 (research client)"})
            answer = connection.getresponse().read()
        finally:
            connection.close()
        if not answer.startswith(b"PK"):
            raise SystemExit("OpenDART did not hand out the list of companies")
        path.write_bytes(answer)
    with zipfile.ZipFile(io.BytesIO(path.read_bytes())) as bundle:
        companies = ElementTree.fromstring(bundle.read(bundle.infolist()[0])).iter("list")
    return {company.findtext("stock_code"): (company.findtext("corp_code"), company.findtext("corp_name")) for company in companies}


def body(row: dict, unreadable: set[str]) -> bytes | None:
    """The body of one filing, asked for once; one that OpenDART does not hand out is noted."""
    receipt, raw = row["receipt_no"], WORK / "raw"
    absent = raw / f"{receipt}.absent"
    status = NO_SUCH_FILE if absent.is_file() else bench_corpus.fetch([row], raw, bench_corpus.official_get(key()))[receipt]["status"]
    if status == bench_corpus.DAILY_LIMIT:
        raise SystemExit("OpenDART's daily limit is reached; what was read is saved, so run this again tomorrow")
    if status == "ok":
        return (raw / f"{receipt}.zip").read_bytes()
    if status == NO_SUCH_FILE:
        absent.touch()
    unreadable.add(receipt)
    return None


def own_filings(rows: list[dict], board: str) -> list[dict]:
    """The filings the companies made to one board about themselves."""
    return [row for row in bench_corpus.selected(rows) if row["receipt_no"][8] == board and "자회사의" not in row["title"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--through", type=date.fromisoformat, required=True, help="last day to look for changes, YYYY-MM-DD")
    args = parser.parse_args()
    for folder in ("raw", "lists"):
        (WORK / folder).mkdir(parents=True, exist_ok=True)
    companies = {company["stock_code"]: company for company in json.loads(HISTORIES.read_text(encoding="utf-8"))["companies"]}
    today = dart_companies()
    saved = sorted({row["receipt_no"]: row for row in titles(COLLECTED + BACKFILL)}.values(), key=lambda row: row["receipt_no"])
    asked: set[str] = set()
    unreadable: set[str] = set()

    @functools.cache
    def name_written(receipt: str) -> str:
        asked.add(receipt)
        archive = body({"receipt_no": receipt}, unreadable)
        found = name_of_the_day(archive) if archive else ""
        if not found:
            unreadable.add(receipt)
        return found

    name_in = lambda filing: name_written(filing["receipt_no"])  # noqa: E731
    is_saved = lambda filing: (WORK / "raw" / f"{filing['receipt_no']}.zip").is_file()  # noqa: E731
    names: dict[str, list[tuple[str, str, str]]] = defaultdict(list, {code: list(found) for code, found in READ_BY_HAND.items()})
    notices: dict[str, list[dict]] = defaultdict(list)
    announced = [row for row in saved + later_notices(args.through) if row["stock_code"] in companies
                 and base_form(row["title"]).startswith((NOTICE, SHORT_NAME_NOTICE))]
    for row in announced:
        asked.add(row["receipt_no"])
        archive = body(row, unreadable)
        if archive and base_form(row["title"]) == NOTICE:
            found = notice(row, archive)
            notices[row["stock_code"]] += [found] if found else []
        else:
            found = short_name_replaced(row, archive) if archive else None
            names[row["stock_code"]] += found or []
        if found is None:
            unreadable.add(row["receipt_no"])
    for code, found in notices.items():
        names[code] += given_up(found)

    filed: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for board in (MAIN_BOARD, KOSDAQ, DART):
        for row in own_filings(saved, board):
            filed[row["stock_code"], board].append(row)
    for code, company in companies.items():
        (corp_code, current), board = today[code], MAIN_BOARD if company["market"] == "Y" or filed[code, MAIN_BOARD] else KOSDAQ
        if company["market"] == "E" and not filed[code, board]:
            board = DART
        filings = filed[code, board]
        if board != MAIN_BOARD:  # the notices of KOSDAQ and KONEX tell every change but the last one of a company that has left
            if not filings or company["market"] != "E" or not took_its_name_unannounced(current, notices[code]):
                continue
            filings = filings[-1:] if board == KOSDAQ else filings
        if all(spelled(name_in(end)) != spelled(current) for end in filings[:1] + filings[-1:]):  # renamed, or listed, after the saved listings
            filings = sorted(filings + own_filings(later_filings(corp_code, args.through, board), board), key=lambda row: row["receipt_no"])
            filings = filings[-1:] if board == KOSDAQ else filings
        reports = [row for row in filed[code, DART] if base_form(row["title"]).startswith("주요사항보고서")]
        names[code] += followed(filings, reports, current, company["market"] == "E", name_in, is_saved)

    at_hand = {row["receipt_no"]: row for page in (WORK / "lists").glob("*.json") for row in page_rows(page)[0]}  # whatever a page was read for
    for board in (MAIN_BOARD, KOSDAQ):
        for row in own_filings(list(at_hand.values()), board):
            filed[row["stock_code"], board].append(row)
    for code in [code for code, company in companies.items() if company["market"] == "E"]:
        (corp_code, current), since = today[code], max((day for _, day, _ in names[code]), default="")
        filings = [row for row in filed[code, MAIN_BOARD] or filed[code, KOSDAQ] if row["published_at"] > since]
        names[code] += last_traded_as(sorted(filings, key=lambda row: row["receipt_no"]), current, name_in, is_saved,
                                      functools.partial(later_filings, corp_code, args.through, MAIN_BOARD))

    seed = {code: with_former_names({"name": today[code][1]}, names[code]).get("old") for code in sorted(companies)}
    lines = [f"{json.dumps(code)}: {json.dumps(old, ensure_ascii=False)}" for code, old in seed.items() if old]
    OLD_NAMES.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    print(json.dumps({"companies": len(lines), "names": sum(len(old) for old in seed.values() if old), "notices": len(announced),
                      "filings_read": len(asked - unreadable), "unreadable": sorted(unreadable), "through": str(args.through)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
