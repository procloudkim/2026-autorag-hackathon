"""Does the table row that answers a question reach the models? Questions come from the filings' own tables.

A question names a row and its column, such as "금전대여 결정에서 이율은 얼마인가요?". Every other one leaves out the
filing. It counts when one passage that the product would send holds the row's label and its value, from the
same filing. No model is called, so this says nothing about which passage a model then picks.

    .venv/bin/python -B db/scripts/table_questions.py run db/seed/bench/table-rows.json --out run.json   # AutoRAG and Neo4j must be up
    .venv/bin/python -B db/scripts/table_questions.py make --seed 1 --out new.json --without db/seed/bench/table-rows*.json
"""
import argparse
import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from riskgraph.adapters.analysis_runtime import LocalAnalysisPorts  # noqa: E402
from riskgraph.adapters.filing_tables import table_cells, table_rows  # noqa: E402
from riskgraph.application.analysis import SEARCHED, Analysis  # noqa: E402
from riskgraph.domain.filing import base_form  # noqa: E402
from riskgraph.domain.table_facts import mentions_person, personal, read_table, tables_about_people  # noqa: E402

PER_FILING = 12
NUMBERING = re.compile(r"^\s*(?:\d{1,2}(?:-\d{1,2})?|[가-하])\s*[.)]\s*|^[-\s※*]+")
UNIT = re.compile(r"\((?:원|주|%|명|백만원|천원|억원|건|개|배|회|원/주|통화단위)\)")


def squash(text: str) -> str:
    return "".join(text.split())


def table_rows_with_values(page: bytes) -> list[dict]:
    """What each table row with a number or a day says, without the rows and tables that tell of people."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(page, "html.parser")
    text = " ".join(soup.get_text(" ", strip=True).split())
    places = {id(row): (start, end) for start, end, row in table_rows(soup)}
    about_people = tables_about_people((id(row.find_parent("table")), text[start:end]) for start, end, row in table_rows(soup))
    found = []
    for table in soup.find_all("table"):
        cells = table_cells(table)
        for fact in read_table([row for _, row in cells]):
            label = fact.key or (fact.path[-1] if fact.path else "")
            labels = [*fact.path, *filter(None, (fact.key, fact.column))]
            start, end = places.get(id(cells[fact.row][0]), (0, 0))
            names = " ".join(dict.fromkeys(filter(None, (" ".join(UNIT.sub("", NUMBERING.sub("", name)).split()) for name in labels))))
            if (fact.number is None and fact.day is None or len(squash(fact.text)) < 4 or not label or not names or len(names) > 80
                    or fact.text not in text[start:end] or id(table) in about_people
                    or mentions_person(text[start:end]) or personal("".join(labels), fact.text)):
                continue
            found.append({"names": names, "label": label, "value": fact.text, "day": fact.day is not None, "place": [start, end]})
    return found


def wording(row: dict, title: str, number: int) -> str:
    last = row["names"][-1]
    particle = "은" if "가" <= last <= "힣" and (ord(last) - ord("가")) % 28 else "는"
    return f"{'' if number % 2 else title + '에서 '}{row['names']}{particle} {'언제' if row['day'] else '얼마'}인가요?"


def make(seed: int, without: list[Path]) -> list[dict]:
    ports = LocalAnalysisPorts()
    pages, companies = {}, {}
    for item in ports.evidence():
        if re.search(r"-e\d+-[0-9a-f]{12}-\d+$", item.evidence_id):
            pages.setdefault(item.original_sha256, item)
        elif item.evidence_id.endswith("INDEX-TITLE"):
            companies[item.document_id] = next(iter(item.entities.values()))
    used = {(item["document_id"], item["label"], item["value"]) for path in without for item in json.loads(path.read_text(encoding="utf-8"))}
    rows = defaultdict(lambda: defaultdict(list))
    for path in sorted(set(ports.snapshot.raw_paths.values())):
        source = pages.get(path.stem)
        for row in table_rows_with_values(path.read_bytes()) if source and path.suffix == ".html" else []:
            rows[source.document_id][row["names"]].append((source, row))
    pick, chosen = random.Random(seed), []
    for document_id, named in sorted(rows.items()):
        candidates = [same[0] for same in named.values()  # a name that two rows share does not say which one is meant
                      if len(same) == 1 and (document_id, same[0][1]["label"], same[0][1]["value"]) not in used]
        for source, row in pick.sample(candidates, min(PER_FILING, len(candidates))):
            chosen.append({"id": f"{seed}-{len(chosen):03}", "company": companies[source.document_id], "as_of": source.published_at,
                           "question": wording(row, base_form(source.title), len(chosen)), "document_id": source.document_id,
                           "label": row["label"], "value": row["value"]})
    return chosen


def holds(item: dict, passages) -> bool:
    return any(passage.document_id == item["document_id"] and squash(item["label"]) in squash(passage.quote)
               and squash(item["value"]) in squash(passage.quote) for passage in passages)


class NoModels(LocalAnalysisPorts):
    """The product's own search and graph. What it would send to a model is kept here instead."""
    library = None

    def evidence(self):
        if NoModels.library is None:
            NoModels.library = super().evidence(), self.snapshot, self.metadata
        library, self.snapshot, self.metadata = NoModels.library
        return library

    def extract(self, evidence):
        self.sent = evidence
        return "unverified_missing_key", None, None

    def generate(self, *_):
        raise AssertionError("no model is called here")


def run(items: list[dict]) -> dict:
    rows = []
    for item in items:
        ports = NoModels()
        ports.sent = []
        coverage = Analysis(ports).analyze(item["company"], item["as_of"], item["question"])["coverage"]
        by_id = {evidence.evidence_id: evidence for evidence in ports.evidence()}
        found = [by_id[evidence_id] for evidence_id in coverage["autorag"].get("evidence_ids", [])[:SEARCHED]]
        rows.append({"id": item["id"], "search": coverage["autorag"]["status"], "graph": coverage["graph"]["status"],
                     "found": holds(item, found), "sent": holds(item, ports.sent), "characters": sum(len(passage.quote) for passage in ports.sent)})
    failed = [row["id"] for row in rows if "unavailable" in (row["search"], row["graph"])]  # an outage is no answer
    return {"snapshot": ports.etl()["run_id"], "questions": len(rows), "found": sum(row["found"] for row in rows),
            "sent": sum(row["sent"] for row in rows), "failed": failed, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    making, running = commands.add_parser("make"), commands.add_parser("run")
    making.add_argument("--seed", type=int, required=True)
    making.add_argument("--without", type=Path, nargs="*", default=[])
    running.add_argument("questions", type=Path)
    for command in (making, running):
        command.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = make(args.seed, args.without) if args.command == "make" else run(json.loads(args.questions.read_text(encoding="utf-8")))
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "rows"} if args.command == "run" else {"questions": len(result)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
