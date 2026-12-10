"""Local manifest, AutoRAG CLI and Neo4j adapters for the analysis use case."""

from datetime import date
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
from urllib.parse import urlsplit

from riskgraph.application.analysis import AnalysisUnavailable, Evidence
from riskgraph.adapters.qwen import generate_in_worker


ROOT = Path(__file__).resolve().parents[3]
CORPUS = ROOT / "corpus/dev03"
SCOPE = PurePosixPath("/corpus/dev03")
PRIVATE = Path.home() / ".config/riskgraph"
PATH_QUERY = ROOT / "db/neo4j/queries/dev03_two_hop.cypher"


class LocalAnalysisPorts:
    def evidence(self) -> list[Evidence]:
        rows = []
        try:
            with (ROOT / "data/manifest.jsonl").open(encoding="utf-8") as manifest:
                for line in manifest:
                    if not line.strip():
                        continue
                    doc = json.loads(line)
                    if doc["status"] != "verified" or not doc["published_at"]:
                        continue
                    published = date.fromisoformat(doc["published_at"]).isoformat()
                    rows.extend(local_excerpt(doc, item, published) for item in doc["evidence"])
            if len({item.evidence_id for item in rows}) != len(rows):
                raise ValueError("duplicate evidence")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise AnalysisUnavailable from exc
        return rows

    def search(self, company, question, allowed):
        try:
            response = subprocess.run(
                ["docker", "exec", "autorag-hackathon", "autorag", "lite", "retrieve",
                 f"기업 {company} {question}", "--scope", str(SCOPE), "--top-k", "60", "--json"],
                capture_output=True, check=True, timeout=45,
            )
            data = json.loads(response.stdout)
            if data.get("ok") is not True or not isinstance(data.get("results"), list):
                raise ValueError("invalid retrieval response")
            seeds = []
            methods = set()
            for hit in data["results"]:
                path = PurePosixPath(hit["source"])
                if path.parent == SCOPE and path.suffix == ".txt" and path.stem in allowed:
                    seeds.append(path.stem)
                    if isinstance(hit.get("method"), str):
                        methods.add(hit["method"])
            return seeds, sorted(methods), data.get("stale") is True
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise AnalysisUnavailable from exc

    def paths(self, company, cutoff, allowed, seeds):
        from neo4j import GraphDatabase, Query, RoutingControl
        from neo4j.exceptions import DriverError, Neo4jError

        try:
            username, password = (PRIVATE / "neo4j-auth").read_text(encoding="utf-8").rstrip("\r\n").split("/", 1)
            if not username or not password:
                raise ValueError("empty graph credential")
            query = Query(PATH_QUERY.read_text(encoding="utf-8"), timeout=8)
            subjects = sorted({
                entity_id for item in allowed.values() for entity_id, name in item.entities.items()
                if name == company
            })
            paths = []
            with GraphDatabase.driver(
                "bolt://127.0.0.1:7687", auth=(username, password),
                connection_timeout=4, connection_acquisition_timeout=5, max_transaction_retry_time=0,
            ) as driver:
                for subject in subjects:
                    records, _, _ = driver.execute_query(
                        query, subject=subject, cutoff=cutoff, allowed_ids=list(allowed), seed_ids=seeds,
                        budget=4, database_="neo4j", routing_=RoutingControl.READ,
                    )
                    paths.extend(record.data() for record in records)
            return paths[:4]
        except (OSError, ValueError, DriverError, Neo4jError) as exc:
            raise AnalysisUnavailable from exc

    def generate(self, company, cutoff, question, evidence):
        return generate_in_worker(company, cutoff, question, evidence)


def local_excerpt(doc, item, published):
    evidence_id = item["evidence_id"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", evidence_id):
        raise ValueError("invalid evidence identifier")
    source_url = item.get("capture_url", doc["source_url"])
    url = urlsplit(source_url)
    if url.scheme != "https" or not url.hostname or url.username is not None:
        raise ValueError("invalid published source")
    excerpt = CORPUS / f"{evidence_id}.txt"
    quote = ""
    if not excerpt.is_symlink() and excerpt.is_file():
        with excerpt.open(encoding="utf-8") as handle:
            text = handle.read(8193).strip()
        if len(text) <= 8192 and text.startswith(item["anchor"]):
            quote = text
    return Evidence(
        evidence_id, doc["document_id"], doc["title"], published, source_url, item["location"],
        quote, {entry["id"]: entry["name"] for entry in item["entities"]}, item.get("stance", "risk"),
    )
