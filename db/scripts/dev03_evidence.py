"""Acquire official RiskGraph evidence and probe its local graph."""

import argparse
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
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


def compare(driver, documents):
    import duckdb
    from neo4j import RoutingControl

    cases = [
        ("sillajen", "2019-07-10", ["전환사채", "무용성", "수익률"]),
        ("taeyoung", "2023-06-30", ["PF", "보증", "상환부담"]),
        ("youngpoong", "2023-08-31", ["최대주주", "담보", "대양금속"]),
        ("sillajen", "2019-03-18", ["전환사채", "무용성", "수익률"]),
    ]
    sql = (DB / "duckdb/queries/dev03_keyword.sql").read_text()
    cypher = (DB / "neo4j/queries/dev03_two_hop.cypher").read_text()
    budget = 4
    with duckdb.connect(":memory:") as connection:
        for subject, cutoff, terms in cases:
            eligible = eligible_documents(documents, cutoff)
            snippets = local_evidence(eligible)
            ranked = connection.execute(sql, [snippets, terms, budget]).fetchall()
            available = {item["evidence_id"] for item in snippets}
            records, _, _ = driver.execute_query(
                cypher, subject=subject, cutoff=cutoff, allowed_ids=sorted(available),
                budget=1, database_="neo4j", routing_=RoutingControl.READ,
            )
            paths = [record.data() for record in records]
            graph_ids = {evidence_id for path in paths for evidence_id in path["evidence_ids"]}
            hybrid_candidates = list(dict.fromkeys(
                [evidence_id for path in paths for evidence_id in path["evidence_ids"]]
                + [evidence_id for evidence_id, _ in ranked]
            ))[:budget]
            print(json.dumps({
                "subject": subject, "cutoff": cutoff, "evidence_budget": budget,
                "b0_keyword": ranked, "e1_graph_probe_candidates": hybrid_candidates,
                "graph_paths": paths, "verdict": verdict(paths, available),
                "b0_path_coverage": bool(graph_ids and graph_ids <= {row[0] for row in ranked}),
            }, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["fetch", "load", "compare"])
    command = parser.parse_args().command
    try:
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
        print(f"DEV-03 {command} failed: {type(error).__name__}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
