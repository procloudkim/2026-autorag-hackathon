"""Build the fact tables: every filing table becomes typed, checked rows that SQL can answer from."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import chain
import io
import json
import os
from pathlib import Path
import re
import sys
import warnings
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import bench_corpus  # noqa: E402
from riskgraph.domain.fact_proposal import accepted  # noqa: E402
from riskgraph.domain.table_facts import read_table, sum_failures, unread_rows  # noqa: E402

DATABASE = ROOT / ".scratch/bench/facts.duckdb"
SPACE = re.compile(r"\s+")
BRACKETS = re.compile(r"\[[^\]]*\]")
PLEDGE_FORM = "주식등의대량보유상황보고서"


def tables(archive: bytes) -> list[list[list[tuple[str, int, int]]]]:
    """Each table as rows of (text, rowspan, colspan); nested tables are read on their own."""
    from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

    with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
        raw = bundle.read(bundle.infolist()[0])
    try:
        markup = raw.decode("utf-8")
    except UnicodeDecodeError:
        markup = raw.decode("cp949", "replace")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", XMLParsedAsHTMLWarning)
        soup = BeautifulSoup(markup, "html.parser")
    found = []
    for table in soup.find_all("table"):
        rows = [[(" ".join(cell.get_text(" ").split()), int(cell.get("rowspan") or 1), int(cell.get("colspan") or 1))
                 for cell in row.find_all(["td", "th", "tu", "te"], recursive=False)]
                for row in table.find_all("tr") if row.find_parent("table") is table]
        if any(rows):
            found.append([cells for cells in rows if cells])
    return found


PERSONAL_LABEL = ("생년월일", "출생", "주민등록", "주소", "연락처", "전화", "이메일")
RESIDENT_NUMBER = re.compile(r"\d{6}\s*-\s*[1-4]\d{6}")


def personal(label: str, value: str = "") -> bool:
    """What identifies a person (birth date, address, contact, resident number) is never stored."""
    return any(word in label for word in PERSONAL_LABEL) or bool(RESIDENT_NUMBER.search(value))


def _label(fact) -> str:
    return (fact.column or "") + (fact.key or "") + "".join(fact.path)


def correction_failures(facts) -> list[str]:
    """In a correction filing, the value written under 정정후 must be the value the corrected form states."""
    squash = lambda text: SPACE.sub("", text)  # noqa: E731
    body = {}
    for fact in facts:
        if fact.key is None:
            body.setdefault(squash(fact.path[-1]), []).append(fact)
    failures = []
    for fact in facts:
        stated = body.get(squash(fact.key or ""), [])
        if not fact.column or squash(fact.column) != "정정후" or len(stated) != 1:
            continue
        typed = fact.number is not None or fact.day is not None
        # typed values compare by value so notation does not matter; text may quote only the changed part
        agrees = ((fact.number, fact.day) == (stated[0].number, stated[0].day) if typed
                  else squash(fact.text) in squash(stated[0].text))
        if not agrees:
            failures.append(f"{fact.key}: 정정후 '{fact.text}', 본문 '{stated[0].text}'")
    return failures


def document(row, archive: bytes, proposals: dict | None = None) -> dict:
    text, company = bench_corpus.body_text(archive)
    read = tables(archive)
    facts = [fact for number, table in enumerate(read) for fact in read_table(table, number)
             if not personal(_label(fact), fact.text)]
    proposed, rejections = [], Counter()
    for number, saved in (proposals or {}).items():
        confirmed, rejected = accepted(read[int(number)], int(number), unread_rows(read[int(number)]), saved["proposals"])
        proposed += [fact for fact in confirmed if not personal(_label(fact), fact.text)]
        rejections.update(rejected)
    flat = SPACE.sub("", text)
    failures = [("sum", detail) for detail in sum_failures(facts)]
    failures += [("correction", detail) for detail in correction_failures(facts)]
    failures += [("not_in_source", f"{' > '.join(fact.path)}: '{fact.text}'") for fact in facts
                 if SPACE.sub("", fact.text) not in flat]
    failures = [failure for failure in failures if not personal(failure[1], failure[1])]
    original = [fact.day for fact in facts if fact.day and fact.path and SPACE.sub("", fact.path[-1]).endswith("정정관련공시서류제출일")]
    return {"document_id": f"DART-{row['receipt_no']}", "company": company or row["company"], "form": row["title"],
            "base_form": BRACKETS.sub("", row["title"]).strip(), "corrects_day": original[0] if original else None,
            "published_at": row["published_at"], "source_url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={row['receipt_no']}",
            "tables": len(read), "rows": sum(len(cells) >= 2 for table in read for cells in table),
            "unread_rows": sum(len(unread_rows(table)) for table in read), "facts": facts, "failures": failures,
            "proposed": proposed, "proposal_rejections": rejections,
            "recovered_rows": len({(fact.table, fact.row) for fact in proposed})}


def documents(rows, raw: Path, proposals: Path | None = None):
    for row in rows:
        path = raw / f"{row['receipt_no']}.zip"
        saved = proposals / f"{row['receipt_no']}.json" if proposals else None
        offered = json.loads(saved.read_text(encoding="utf-8")) if saved and saved.is_file() else None
        yield row, document(row, path.read_bytes(), offered) if path.is_file() else None


def pledge_documents(active: Path):
    """Pledge-contract sections of the ownership reports kept in the local snapshot; the identity column is never stored."""
    captures = json.loads(active.read_text(encoding="utf-8"))["raw_paths"]
    catalog = map(json.loads, (ROOT / "data/filing-recipe/source-catalog.jsonl").read_text(encoding="utf-8").splitlines())
    filed_as = {entry["receipt_no"]: entry["filing_company"] for entry in catalog}  # the DART index shows today's name
    for key, path in sorted(captures.items()):
        receipt, _, section = key.removeprefix("DART-").partition("-")
        if not section.startswith("e15-"):
            continue
        from bs4 import BeautifulSoup

        index = BeautifulSoup(Path(captures[f"DART-{receipt}-INDEX"]).read_bytes(), "html.parser")
        company, title, day = index.title.get_text().strip().split("/")
        if not title.startswith(PLEDGE_FORM):
            continue
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("section.html", Path(path).read_bytes())
        row = {"receipt_no": receipt, "title": title, "company": filed_as.get(receipt, company), "published_at": day.strip().replace(".", "-")}
        yield row, document(row, archive.getvalue())


def build(rows, raw: Path, database: Path, extra=(), proposals: Path | None = None) -> dict:
    """Rebuild the fact database from the saved filings and return the coverage report."""
    import duckdb

    queries = ROOT / "db/duckdb"
    insert_document, insert_fact, insert_failure = (
        (queries / "queries/fact_stage.sql").read_text(encoding="utf-8").strip().rstrip(";").split(";"))
    report = Counter()
    failures, rejections, per_form = Counter(), Counter(), {}
    fresh = database.with_suffix(".building")
    for stale in (fresh, Path(f"{fresh}.wal")):  # an interrupted build leaves both behind
        stale.unlink(missing_ok=True)
    with duckdb.connect(str(fresh)) as connection:
        connection.execute("BEGIN")  # one transaction: per-row commits made the full build take minutes
        connection.execute((queries / "migrations/fact_001_tables.sql").read_text(encoding="utf-8"))
        for row, read in chain(documents(rows, raw, proposals), extra):
            if read is None:
                report["missing"] += 1
                continue
            facts = read["facts"]
            connection.execute(insert_document, [read["document_id"], read["company"], read["form"], read["base_form"],
                                                 read["published_at"], read["corrects_day"], read["source_url"], read["tables"], read["rows"], read["unread_rows"], len(facts)])
            proposed = read.get("proposed", [])
            # The one gate every path passes through: rule-read tables, model proposals and the pledge reports.
            if any(personal(_label(fact), fact.text) for fact in [*facts, *proposed]):
                raise ValueError(f"personal data would be stored from {read['document_id']}")
            if facts or proposed:
                connection.executemany(insert_fact, [
                    [read["document_id"], fact.table, fact.row, " > ".join(fact.path), fact.key, fact.column, fact.text,
                     fact.number, fact.day, fact.unit, origin]
                    for origin, group in (("table", facts), ("proposal", proposed)) for fact in group])
            rejections.update(read.get("proposal_rejections", {}))
            report.update(proposed_facts=len(proposed), recovered_rows=read.get("recovered_rows", 0))
            if read["failures"]:
                connection.executemany(insert_failure, [[read["document_id"], rule, detail] for rule, detail in read["failures"]])
            report.update(documents=1, tables=read["tables"], rows=read["rows"], unread_rows=read["unread_rows"], facts=len(facts),
                          numeric_facts=sum(fact.number is not None for fact in facts),
                          dated_facts=sum(fact.day is not None for fact in facts), documents_without_facts=not facts)
            failures.update(rule for rule, _ in read["failures"])
            form = per_form.setdefault(re.sub(r"\[[^\]]*\]|\([^)]*\)", "", read["form"]).strip(), Counter())
            form.update(documents=1, facts=len(facts), rows=read["rows"], unread_rows=read["unread_rows"])
        connection.execute((queries / "queries/fact_cases.sql").read_text(encoding="utf-8"))
        cases = dict(connection.execute((queries / "queries/fact_case_counts.sql").read_text(encoding="utf-8")).fetchall())
        connection.execute("COMMIT")
    os.replace(fresh, database)
    summary = {name: report[name] for name in ("documents", "missing", "tables", "rows", "unread_rows", "facts",
                                               "numeric_facts", "dated_facts", "documents_without_facts",
                                               "proposed_facts", "recovered_rows")}
    summary["row_coverage"] = round(1 - report["unread_rows"] / report["rows"], 4) if report["rows"] else None
    summary["failures"] = dict(failures)
    summary["cases"] = cases
    summary["proposal_rejections"] = dict(rejections)
    summary["forms"] = {name: dict(counts) for name, counts in sorted(per_form.items(), key=lambda item: -item[1]["documents"])}
    return summary


def write_review(rows, raw: Path, path: Path, sample: int = 30) -> None:
    """Every failed check plus a seeded sample of numbers and dates, one decision line each."""
    numeric, failed = [], []
    for _, read in documents(rows, raw):
        if read:
            numeric += [(read, fact) for fact in read["facts"] if fact.number is not None or fact.day is not None]
            failed += [(read, rule, detail) for rule, detail in read["failures"]]
    numeric.sort(key=lambda pair: sha256(
        f"{pair[0]['document_id']}/{pair[1].table}/{pair[1].row}/{pair[1].column}".encode()).hexdigest())
    blocks = ["# 사실 테이블 검수\n\nDB에 들어간 값이 원문과 같은지 봅니다. 맞으면 ㅇ, 틀리면 ㄱ을 적고 이유를 메모에 남겨 주세요. "
              "위쪽은 규칙 검사에 걸린 건 전부, 아래쪽은 무작위 표본입니다."]
    decision = ["", "판정(ㅇ 맞음 / ㄱ 틀림): ", "메모: "]
    for number, (read, rule, detail) in enumerate(failed, 1):
        blocks.append("\n".join([f"## X{number} | 검사 실패 | {rule} | {read['document_id']}", "",
                                 f"문서: {read['company']} / {read['form']} / {read['published_at']} 공개",
                                 f"내용: {detail}", f"원문: {read['source_url']}"] + decision))
    for number, (read, fact) in enumerate(numeric[:sample], 1):
        where = " > ".join(fact.path) + (f" | 행 {fact.key} | 열 {fact.column}" if fact.key is not None else "")
        value = fact.day or f"{fact.number:f}{' ' + fact.unit if fact.unit else ''}"
        blocks.append("\n".join([f"## F{number:02d} | {read['form']} | {read['company']} | {read['published_at']} 공개", "",
                                 f"항목: {where}", f"DB 값: {value}   (원문 표기: {fact.text})", f"원문: {read['source_url']}"] + decision))
    path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build", "review"])
    args = parser.parse_args()
    rows, raw = bench_corpus.selected(bench_corpus.index_rows()), bench_corpus.WORK / "raw"
    originals = ROOT / "db/seed/bench/corpus-b-originals.json"  # originals of loaded corrections, outside the two weeks
    known = {row["receipt_no"] for row in rows}
    rows += [row for row in json.loads(originals.read_text(encoding="utf-8")) if row["receipt_no"] not in known] if originals.is_file() else []
    if args.command == "review":
        target = ROOT / ".scratch/bench/facts-review.md"
        write_review(rows, raw, target)
        print(target)
        return
    active = ROOT / ".scratch/dev03-etl/active.json"
    report = build(rows, raw, DATABASE, extra=pledge_documents(active) if active.is_file() else (),
                   proposals=ROOT / ".scratch/bench/proposals")
    print(json.dumps({key: value for key, value in report.items() if key != "forms"}, ensure_ascii=False))
    for name, counts in list(report["forms"].items())[:12]:
        print(f"  {counts['documents']:4d}건  사실 {counts['facts']:6d}  못 읽은 행 {counts['unread_rows']:5d}/{counts['rows']:5d}  {name}")
    return report


if __name__ == "__main__":
    main()
