"""Build the fact tables: every filing table becomes typed, checked rows that SQL can answer from."""

import argparse
import io
import json
import os
import re
import sys
import zipfile
from collections import Counter
from hashlib import sha256
from itertools import chain
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import bench_corpus  # noqa: E402

from riskgraph.domain.fact_proposal import accepted  # noqa: E402
from riskgraph.domain.filing import (  # noqa: E402
    STATE_FORMS,
    apply_version,
    base_form,
    corrected_day,
    declared_first_day,
    families,
    names_first_filing,
    sources_by_receipt,
    verified_corp_code,
)
from riskgraph.domain.table_facts import (  # noqa: E402
    correction_failures,
    correction_notes,
    personal,
    read_table,
    sum_failures,
    unread_rows,
)

DATABASE = ROOT / ".scratch/bench/facts.duckdb"
SPACE = re.compile(r"\s+")


def tables(archive: bytes) -> list[list[list[tuple[str, int, int]]]]:
    """Each table as rows of (text, rowspan, colspan); nested tables are read on their own."""
    found = []
    for table in bench_corpus.parsed(archive).find_all("table"):
        rows = [[(" ".join(cell.get_text(" ").split()), int(cell.get("rowspan") or 1), int(cell.get("colspan") or 1))
                 for cell in row.find_all(["td", "th", "tu", "te"], recursive=False)]
                for row in table.find_all("tr") if row.find_parent("table") is table]
        if any(rows):
            found.append([cells for cells in rows if cells])
    return found


def _storable(fact) -> bool:
    return not personal((fact.column or "") + (fact.key or "") + "".join(fact.path), fact.text)


def document(row, archive: bytes, proposals: dict | None = None) -> dict:
    """One filing read into facts, confirmed proposals and check failures.

    Every load path goes through here, and this is where what could identify a person is left out and counted.
    The checks run on what is kept, so their messages cannot quote what was left out."""
    text, company = bench_corpus.body_text(archive)
    read = tables(archive)
    every = [fact for number, table in enumerate(read) for fact in read_table(table, number)]
    proposed, rejections = [], Counter()
    for number, saved in (proposals or {}).items():
        confirmed, rejected = accepted(read[int(number)], int(number), unread_rows(read[int(number)]), saved["proposals"])
        proposed += confirmed
        rejections.update(rejected)
    facts, kept = [fact for fact in every if _storable(fact)], [fact for fact in proposed if _storable(fact)]
    flat = SPACE.sub("", text)
    failures = [("sum", item, detail) for item, detail in sum_failures(facts)]
    failures += [("correction", item, detail) for item, detail in correction_failures(facts)]
    missing = [fact for fact in facts + kept if SPACE.sub("", fact.text) not in flat]
    failures += [("not_in_source", " > ".join(fact.path), f"{' > '.join(fact.path)}: '{fact.text}'") for fact in missing]
    title = row["title"]
    first = declared_first_day(text, row["published_at"]) if names_first_filing(title) else None
    return {"document_id": f"DART-{row['receipt_no']}", "company": company or row["company"], "form": title,
            "base_form": base_form(title), "corrects_day": first or corrected_day(facts, title, row["published_at"]),
            "corp_code": row.get("corp_code") or row.get("dart_corp_code"),
            "published_at": row["published_at"], "source_url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={row['receipt_no']}",
            "tables": len(read), "rows": sum(len(cells) >= 2 for table in read for cells in table),
            "unread_rows": sum(len(unread_rows(table)) for table in read), "facts": facts, "failures": failures,
            "notes": correction_notes(text), "source_missing": set(missing),
            "proposed": kept, "proposal_rejections": rejections,
            "personal_dropped": len(every) - len(facts) + len(proposed) - len(kept),
            "recovered_rows": len({(fact.table, fact.row) for fact in kept})}


def documents(rows, raw: Path, proposals: Path | None = None):
    for row in rows:
        path = raw / f"{row['receipt_no']}.zip"
        saved = proposals / f"{row['receipt_no']}.json" if proposals else None
        offered = json.loads(saved.read_text(encoding="utf-8")) if saved and saved.is_file() else None
        yield row, document(row, path.read_bytes(), offered) if path.is_file() else None


def pledge_documents(active: Path):
    """Pledge-contract sections of the ownership reports kept in the local snapshot."""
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
        if not title.startswith(STATE_FORMS):
            continue
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("section.html", Path(path).read_bytes())
        row = {"receipt_no": receipt, "title": title, "company": filed_as.get(receipt, company), "published_at": day.strip().replace(".", "-")}
        yield row, document(row, archive.getvalue())


def build(rows, raw: Path, database: Path, extra=(), proposals: Path | None = None, *, titles=(), versions=None) -> dict:
    """Rebuild the fact database from the saved filings and return the coverage report."""
    import duckdb

    sql = lambda name: (ROOT / "db/duckdb" / name).read_text(encoding="utf-8")  # noqa: E731
    insert_document, insert_fact, insert_failure = sql("queries/fact_stage.sql").strip().rstrip(";").split(";")
    sources = sources_by_receipt(titles)
    report = Counter()
    failures, rejections, per_form, loaded = Counter(), Counter(), {}, []
    database.parent.mkdir(parents=True, exist_ok=True)
    fresh = database.with_suffix(".building")
    for stale in (fresh, Path(f"{fresh}.wal")):  # an interrupted build leaves both behind
        stale.unlink(missing_ok=True)
    with duckdb.connect(str(fresh)) as connection:
        connection.execute("BEGIN")  # one transaction: per-row commits made the full build take minutes
        connection.execute(sql("migrations/fact_001_tables.sql"))
        connection.execute(sql("migrations/fact_002_macros.sql"))
        connection.execute(sql("migrations/fact_003_correction_notes.sql"))
        for row, read in chain(documents(rows, raw, proposals), extra):
            if read is None:
                report["missing"] += 1
                continue
            source = sources.get(row["receipt_no"])
            if source:
                read["corp_code"] = verified_corp_code(read, source)
            if versions:
                apply_version(read, versions)
            facts, proposed = read["facts"], read.get("proposed", [])
            connection.execute(insert_document, [read["document_id"], read["company"], read["form"], read["base_form"],
                                                 read["published_at"], read["corrects_day"], read["source_url"],
                                                 read["tables"], read["rows"], read["unread_rows"], len(facts), read.get("corp_code")])
            loaded.append(read)
            if facts or proposed:
                connection.executemany(insert_fact, [
                    [read["document_id"], fact.table, fact.row, " > ".join(fact.path), fact.key, fact.column, fact.text,
                     fact.number, fact.day, fact.unit, origin,
                     read["notes"].get(SPACE.sub("", fact.text)) if read["notes"] else None, fact in read["source_missing"]]
                    for origin, group in (("table", facts), ("proposal", proposed)) for fact in group])
            if read["failures"]:
                connection.executemany(insert_failure, [[read["document_id"], *failure] for failure in read["failures"]])
            rejections.update(read.get("proposal_rejections", {}))
            failures.update(rule for rule, _, _ in read["failures"])
            report.update(documents=1, tables=read["tables"], rows=read["rows"], unread_rows=read["unread_rows"], facts=len(facts),
                          numeric_facts=sum(fact.number is not None for fact in facts),
                          dated_facts=sum(fact.day is not None for fact in facts), documents_without_facts=not facts,
                          proposed_facts=len(proposed), recovered_rows=read.get("recovered_rows", 0),
                          personal_dropped=read.get("personal_dropped", 0))
            form = per_form.setdefault(re.sub(r"\([^)]*\)", "", read["base_form"]).strip(), Counter())
            form.update(documents=1, facts=len(facts), rows=read["rows"], unread_rows=read["unread_rows"])
        if loaded:
            links = families(loaded, sources.values())
            connection.executemany(sql("queries/fact_family.sql"), [[family, first, doc_id] for doc_id, (family, first) in links.items()])
            for doc_id, (family, _) in links.items():
                if family is None:
                    reason = "정정 이력의 대상일이 DART 최초 공개일보다 앞서 대체를 유보했습니다."
                    connection.execute(insert_failure, [doc_id, "correction_target", "", reason])
                    failures["correction_target"] += 1
        connection.execute(sql("queries/fact_cases.sql"))
        cases = dict(connection.execute(sql("queries/fact_case_counts.sql")).fetchall())
        connection.execute("COMMIT")
    os.replace(fresh, database)
    summary = {name: report[name] for name in ("documents", "missing", "tables", "rows", "unread_rows", "facts",
                                               "numeric_facts", "dated_facts", "documents_without_facts",
                                               "proposed_facts", "recovered_rows", "personal_dropped")}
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
            failed += [(read, rule, detail) for rule, _, detail in read["failures"]]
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
    # originals of loaded corrections outside the two weeks, then the filings of the thirty preliminary pairs
    for name in ("corpus-b-originals.json", "comparison-filings.json"):
        more, known = ROOT / "db/seed/bench" / name, {row["receipt_no"] for row in rows}
        rows += [row for row in json.loads(more.read_text(encoding="utf-8")) if row["receipt_no"] not in known] if more.is_file() else []
    if args.command == "review":
        target = ROOT / ".scratch/bench/facts-review.md"
        write_review(rows, raw, target)
        print(target)
        return
    from case_sample import BACKFILL, COLLECTED, titles

    active = ROOT / ".scratch/dev03-etl/active.json"
    report = build(rows, raw, DATABASE, extra=pledge_documents(active) if active.is_file() else (),
                   proposals=ROOT / ".scratch/bench/proposals", titles=titles(COLLECTED + BACKFILL),
                   versions=bench_corpus.filing_versions())
    print(json.dumps({key: value for key, value in report.items() if key != "forms"}, ensure_ascii=False))
    for name, counts in list(report["forms"].items())[:12]:
        print(f"  {counts['documents']:4d}건  사실 {counts['facts']:6d}  못 읽은 행 {counts['unread_rows']:5d}/{counts['rows']:5d}  {name}")
    return report


if __name__ == "__main__":
    main()
