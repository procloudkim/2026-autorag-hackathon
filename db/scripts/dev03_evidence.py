"""Acquire official RiskGraph evidence and probe its local graph."""

import argparse
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "corpus/dev03"
MANIFEST = ROOT / "data/manifest.jsonl"
DB = ROOT / "db"


def manifest():
    return [json.loads(line) for line in MANIFEST.read_text(encoding="utf-8").splitlines()]


def eligible_documents(documents, cutoff):
    cutoff_date = date.fromisoformat(cutoff)
    return [
        doc for doc in documents
        if doc["status"] == "verified" and doc["published_at"]
        and date.fromisoformat(doc["published_at"]) <= cutoff_date
    ]


def verdict(paths, available_evidence):
    if any(set(path["evidence_ids"]) <= available_evidence for path in paths):
        return "supported"
    return "abstain"


def retrieve(url):
    request = Request(url, headers={"User-Agent": "RiskGraph source verification/1.0"})
    with urlopen(request, timeout=20) as response:
        return response.read()


def plain_text(content, page):
    if page is not None:
        from pypdf import PdfReader

        text = PdfReader(BytesIO(content)).pages[page - 1].extract_text()
    else:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(content, "html.parser")
        text = soup.get_text(" ", strip=True)
    return " ".join(text.split())


def acquire(documents):
    CORPUS.mkdir(mode=0o700, parents=True, exist_ok=True)
    for doc in eligible_documents(documents, "9999-12-31"):
        originals = {}
        excerpts = {}
        for item in doc["evidence"]:
            url = item.get("capture_url", doc["source_url"])
            if url not in originals:
                originals[url] = retrieve(url)
            text = plain_text(originals[url], item.get("page"))
            start = text.index(item["anchor"])
            end = text.index(item["end_anchor"], start + len(item["anchor"]))
            excerpts[item["evidence_id"]] = text[start:end].strip()
        if doc["source_url"] not in originals:
            originals[doc["source_url"]] = retrieve(doc["source_url"])
        for number, (url, content) in enumerate(originals.items(), 1):
            original = CORPUS / f"{doc['document_id']}-{number}.{doc['format']}"
            original.write_bytes(content)
            print(json.dumps({"original": original.name, "url": url, "sha256": sha256(content).hexdigest()}))
        for evidence_id, text in excerpts.items():
            (CORPUS / f"{evidence_id}.txt").write_text(text + "\n", encoding="utf-8")


def bolt():
    from neo4j import GraphDatabase

    credential = Path.home() / ".config/riskgraph/neo4j-auth"
    auth = tuple(credential.read_text().rstrip("\r\n").split("/", 1))
    if len(auth) != 2 or not all(auth):
        raise ValueError("invalid local credentials")
    return GraphDatabase.driver(
        "bolt://127.0.0.1:7687", auth=auth,
        connection_timeout=5, max_transaction_retry_time=0,
    )


def local_evidence(documents):
    rows = []
    for doc in documents:
        for item in doc["evidence"]:
            path = CORPUS / f"{item['evidence_id']}.txt"
            if path.is_file():
                content = path.read_text(encoding="utf-8").strip()
                if content.startswith(item["anchor"]):
                    rows.append({"evidence_id": item["evidence_id"], "content": content})
    return rows


def graph_rows(documents, available):
    for doc in eligible_documents(documents, "9999-12-31"):
        for item in doc["evidence"]:
            if item["evidence_id"] not in available:
                raise ValueError(f"missing verified local extract: {item['evidence_id']}")
            names = {entity["id"]: entity["name"] for entity in item["entities"]}
            for relation in item["relations"]:
                origin = relation["from"]
                target = relation["to"]
                yield {
                    "origin_id": origin, "origin_name": names[origin],
                    "target_id": target, "target_name": names[target],
                    "kind": relation["type"], "evidence_id": item["evidence_id"],
                    "document_id": doc["document_id"], "published_at": doc["published_at"],
                    "source_url": item.get("capture_url", doc["source_url"]),
                    "location": item["location"], "stance": item.get("stance", "risk"),
                }


def load_graph(driver, documents):
    available = {item["evidence_id"] for item in local_evidence(documents)}
    rows = list(graph_rows(documents, available))
    schema = (DB / "neo4j/migrations/dev03_001_entity_constraint.cypher").read_text()
    query = (DB / "neo4j/queries/dev03_load_evidence.cypher").read_text()
    driver.execute_query(schema, database_="neo4j")
    result, _, _ = driver.execute_query(query, rows=rows, database_="neo4j")
    print(json.dumps({"loaded_relationships": result[0]["loaded"]}))


def scoped_seed_ids(results, scope, allowed):
    paths = (PurePosixPath(result["source"]) for result in results)
    return list(dict.fromkeys(
        path.stem for path in paths
        if str(path.parent) == scope and path.suffix == ".txt" and path.stem in allowed
    ))


def comparison_scope(cutoff, snippets):
    fingerprint = sha256(json.dumps(snippets, sort_keys=True).encode()).hexdigest()[:16]
    directory = CORPUS.parent / "dev03-comparison" / f"{cutoff}-{fingerprint}"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    for item in snippets:
        target = directory / f"{item['evidence_id']}.txt"
        if not target.exists():
            target.write_text(item["content"] + "\n", encoding="utf-8")
    return f"/corpus/dev03-comparison/{directory.name}"


def autorag_seeds(terms, scope, budget, available):
    response = subprocess.run(
        ["docker", "exec", "autorag-hackathon", "autorag", "lite", "retrieve",
         " ".join(terms), "--scope", scope, "--top-k", str(budget), "--strict", "--json"],
        capture_output=True, check=True, timeout=45,
    )
    result = json.loads(response.stdout)
    if not result["ok"] or result["stale"]:
        raise ValueError("AutoRAG retrieval did not validate")
    hits = result["results"]
    seeds = scoped_seed_ids(hits, scope, available)
    accepted_paths = {PurePosixPath(scope, f"{seed}.txt") for seed in seeds}
    methods = sorted({
        hit["method"] for hit in hits if PurePosixPath(hit["source"]) in accepted_paths
    })
    return seeds, methods


def compare(driver, documents):
    import duckdb
    from neo4j import RoutingControl

    cases = [
        ("sillajen", "2019-07-10", ["전환사채", "무용성", "수익률"]),
        ("taeyoung", "2023-06-30", ["PF", "보증", "상환부담"]),
        ("youngpoong", "2023-08-31", ["최대주주", "담보", "대양금속"]),
        ("sillajen", "2019-03-18", ["전환사채", "무용성", "수익률"]),
    ]
    prepared = []
    for subject, cutoff, terms in cases:
        snippets = local_evidence(eligible_documents(documents, cutoff))
        scope = comparison_scope(cutoff, snippets) if snippets else None
        prepared.append((subject, cutoff, terms, snippets, scope))
    subprocess.run(
        ["docker", "exec", "autorag-hackathon", "autorag", "lite", "refresh", "--json"],
        capture_output=True, check=True, timeout=90,
    )
    sql = (DB / "duckdb/queries/dev03_keyword.sql").read_text()
    cypher = (DB / "neo4j/queries/dev03_two_hop.cypher").read_text()
    budget = 4
    with duckdb.connect(":memory:") as connection:
        for subject, cutoff, terms, snippets, scope in prepared:
            ranked = connection.execute(sql, [snippets, terms, budget]).fetchall()
            available = {item["evidence_id"] for item in snippets}
            seeds, methods = autorag_seeds(terms, scope, budget, available) if scope else ([], [])
            records, _, _ = driver.execute_query(
                cypher, subject=subject, cutoff=cutoff, allowed_ids=sorted(available),
                seed_ids=seeds, budget=1, database_="neo4j", routing_=RoutingControl.READ,
            )
            paths = [record.data() for record in records]
            graph_ids = {evidence_id for path in paths for evidence_id in path["evidence_ids"]}
            expanded = list(dict.fromkeys(
                [evidence_id for path in paths for evidence_id in path["evidence_ids"]]
                + seeds
            ))[:budget]
            print(json.dumps({
                "subject": subject, "cutoff": cutoff, "evidence_budget": budget,
                "b0_keyword": ranked, "e1_autorag_seeds": seeds, "e1_methods": methods,
                "e1_evidence": expanded, "graph_paths": paths,
                "verdict": verdict(paths, set(expanded)),
                "b0_path_coverage": bool(graph_ids and graph_ids <= {row[0] for row in ranked}),
            }, ensure_ascii=False))


def hydrate_public_filings(work_dir):
    directory = work_dir.resolve() / "public-filings"
    try:
        subprocess.run(
            [sys.executable, "-B", str(ROOT / "data/filing-recipe/hydrate.py"), "--output", str(directory)],
            capture_output=True, check=True, timeout=600,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError(f"public filing hydration failed ({type(error).__name__})") from error
    catalog = directory / "as_of/document-inputs.jsonl"
    if not catalog.is_file() or catalog.stat().st_size == 0:
        raise ValueError("public filing hydration did not produce an as-of catalog")
    return catalog


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["fetch", "load", "compare", "rebuild", "link-selection"])
    parser.add_argument("--namespace", default="dev03-etl-v1")
    parser.add_argument("--work-dir", type=Path, default=ROOT / ".scratch/dev03-etl")
    parser.add_argument("--raw-dir", type=Path, default=CORPUS)
    parser.add_argument("--sources", type=Path, default=ROOT / "data/dev03-sources.json")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--additional-inputs", type=Path)
    parser.add_argument("--additional-document", action="append", default=[])
    parser.add_argument("--filings", type=Path, help="optional pre-cutoff official filing catalog")
    parser.add_argument("--public-filings", action="store_true", help="hydrate the bundled public filing recipe for rebuild")
    parser.add_argument("--as-of", action="append", default=[], metavar="COMPANY=YYYY-MM-DD",
                        help="include a company cutoff graph lookup in the rebuild receipt (repeatable)")
    parser.add_argument("--selection", type=Path, help="local sanitized OpenDART selection receipt")
    options = parser.parse_args()
    command = options.command
    try:
        if options.as_of:
            if command != "rebuild":
                raise ValueError("--as-of requires rebuild")
            from dev03_etl import parse_as_of

            options.as_of = parse_as_of(options.as_of)
        if options.public_filings:
            if command != "rebuild" or options.filings is not None:
                raise ValueError("--public-filings requires rebuild and cannot be combined with --filings")
            options.filings = hydrate_public_filings(options.work_dir)
        if command == "link-selection":
            from dev03_dart_selection import link_files

            if not (options.selection and options.filings):
                raise ValueError("link-selection requires --selection and --filings")
            print(json.dumps(link_files(options.selection, options.filings), ensure_ascii=False))
            return 0
        if command == "rebuild":
            from dev03_etl import rebuild

            print(json.dumps(rebuild(options), ensure_ascii=False, default=str))
            return 0
        documents = manifest()
        if command == "fetch":
            acquire(documents)
        else:
            with bolt() as driver:
                if command == "load":
                    load_graph(driver, documents)
                else:
                    compare(driver, documents)
    except Exception as error:
        detail = f": {error}" if command in {"rebuild", "link-selection"} and isinstance(error, ValueError) else ""
        if command in {"rebuild", "link-selection"}:
            print(json.dumps({"status": "failed", "error": type(error).__name__, "detail": detail.lstrip(": ")}))
        print(f"DEV-03 {command} failed: {type(error).__name__}{detail}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
