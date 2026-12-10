"""Read the active ETL snapshot, AutoRAG index and Neo4j graph."""

from dataclasses import dataclass, replace
from datetime import date
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
from urllib.parse import urlsplit

from riskgraph.application.analysis import AnalysisUnavailable, ETLNotReady, Evidence
from riskgraph.adapters.openai_extraction import extract_in_worker
from riskgraph.adapters.qwen import generate_in_worker


ROOT = Path(__file__).resolve().parents[3]
PRIVATE = Path.home() / ".config/riskgraph"
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")


@dataclass(frozen=True)
class ActiveETL:
    namespace: str
    snapshot: str
    warehouse: Path
    manifest: Path
    corpus: Path
    scope: PurePosixPath


def owned_path(value: str) -> Path:
    path = (ROOT / value).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError("ETL path outside workspace")
    return path


def active_snapshot() -> ActiveETL:
    data = json.loads((ROOT / ".scratch/dev03-etl/active.json").read_text(encoding="utf-8"))
    snapshot, namespace = data["snapshot"], data["namespace"]
    if not IDENTIFIER.fullmatch(snapshot) or not IDENTIFIER.fullmatch(namespace):
        raise ValueError("invalid ETL identifier")
    scope = PurePosixPath("/corpus/dev03-etl", snapshot)
    if data["autorag_scope"] != str(scope):
        raise ValueError("ETL scope does not match active snapshot")
    corpus = owned_path(data["corpus_path"])
    if corpus != ROOT / "corpus/dev03-etl" / snapshot:
        raise ValueError("ETL corpus does not match active snapshot")
    return ActiveETL(namespace, snapshot, owned_path(data["duckdb_path"]),
                     owned_path(data["manifest_path"]), corpus, scope)


class LocalAnalysisPorts:
    def __init__(self):
        self.snapshot = None
        self.metadata = {"status": "not_ready"}

    def etl(self) -> dict:
        return self.metadata

    def evidence(self) -> list[Evidence]:
        import duckdb

        try:
            snapshot = active_snapshot()
            if not snapshot.warehouse.is_file() or not snapshot.corpus.is_dir():
                raise ValueError("incomplete active ETL")
            queries = ROOT / "db/duckdb/queries"
            with duckdb.connect(str(snapshot.warehouse), read_only=True) as warehouse:
                document_count, capture_count = warehouse.execute(
                    (queries / "dev02_etl_tables.sql").read_text(encoding="utf-8")
                ).fetchone()
                evidence_rows = warehouse.execute(
                    (queries / "dev02_etl_evidence.sql").read_text(encoding="utf-8")
                ).fetchall()
            rows = warehouse_evidence(snapshot, evidence_rows)
            if not rows or not any(item.quote for item in rows):
                raise ValueError("empty verified ETL evidence")
            self.snapshot = snapshot
            self.metadata = {
                "status": "ready", "namespace": snapshot.namespace, "run_id": snapshot.snapshot,
                "document_count": document_count, "capture_count": capture_count,
            }
        except (OSError, ValueError, KeyError, TypeError, duckdb.Error) as exc:
            raise ETLNotReady from exc
        return rows

    def search(self, company, question, allowed):
        scope = self.snapshot.scope
        try:
            response = subprocess.run(
                ["docker", "exec", "autorag-hackathon", "autorag", "lite", "retrieve",
                 f"기업 {company} {question}", "--scope", str(scope), "--top-k", "60", "--json"],
                capture_output=True, check=True, timeout=45,
            )
            data = json.loads(response.stdout)
            if data.get("ok") is not True or not isinstance(data.get("results"), list):
                raise ValueError("invalid retrieval response")
            seeds = []
            methods = set()
            for hit in data["results"]:
                path = PurePosixPath(hit["source"])
                if path.parent == scope and path.suffix == ".txt" and path.stem in allowed:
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
            path_query = ROOT / "db/neo4j/queries/dev03_etl_paths.cypher"
            query = Query(path_query.read_text(encoding="utf-8"), timeout=8)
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
                        budget=4, namespace=self.snapshot.namespace, snapshot=self.snapshot.snapshot,
                        database_="neo4j", routing_=RoutingControl.READ,
                    )
                    for record in records:
                        path = record.data()
                        lineage = linked_edges(path, allowed)
                        if lineage is not None:
                            paths.append({**path, "lineage": lineage, "namespace": self.snapshot.namespace,
                                          "run_id": self.snapshot.snapshot})
            return paths[:4]
        except (OSError, ValueError, DriverError, Neo4jError) as exc:
            raise AnalysisUnavailable from exc

    def extract(self, evidence):
        return extract_in_worker(evidence)

    def generate(self, company, cutoff, question, evidence):
        return generate_in_worker(company, cutoff, question, evidence)


def linked_edges(path, allowed):
    names, kinds, ids = path["entities"], path["relations"], path["evidence_ids"]
    if len(names) != 3 or len(kinds) != 2 or len(ids) != 2:
        return None
    lineage = []
    for index, (kind, evidence_id) in enumerate(zip(kinds, ids)):
        evidence = allowed.get(evidence_id)
        edge = (names[index], kind.removeprefix("RG_ETL_"), names[index + 1])
        if not evidence or edge not in evidence.relations:
            return None
        fields = evidence.citation()
        fields.pop("quote")
        lineage.append({"from": edge[0], "kind": edge[1], "to": edge[2], **fields})
    return lineage


def warehouse_evidence(snapshot, evidence_rows):
    entries = {}
    for row in evidence_rows:
        (evidence_id, document_id, title, published, source_url, location, quote,
         sha, start, end, page, normalized_sha, filename, origin_id, origin, target_id,
         target, kind, stance) = row
        if not IDENTIFIER.fullmatch(evidence_id):
            raise ValueError("invalid evidence identifier")
        url = urlsplit(source_url)
        if url.scheme != "https" or not url.hostname or url.username is not None:
            raise ValueError("invalid published source")
        if not re.fullmatch(r"[a-f0-9]{64}", sha) or not re.fullmatch(r"[a-f0-9]{64}", normalized_sha):
            raise ValueError("missing ETL source SHA")
        if not (0 <= start < end and end - start == len(quote)):
            raise ValueError("invalid ETL source span")
        names = {origin_id: origin, target_id: target}
        relation = (origin, kind, target)
        current = entries.get(evidence_id)
        if current is not None:
            entries[evidence_id] = replace(
                current, entities={**current.entities, **names}, relations=(*current.relations, relation)
            )
            continue
        indexed = snapshot.corpus / f"{evidence_id}.txt"
        validated = ""
        if not indexed.is_symlink() and indexed.is_file():
            with indexed.open(encoding="utf-8") as handle:
                if handle.read(8193).rstrip("\r\n") == quote:
                    validated = quote
        entries[evidence_id] = Evidence(
            evidence_id, document_id, title, date.fromisoformat(published).isoformat(),
            source_url, location, validated, names, stance, sha, start, end, (relation,),
        )
    return list(entries.values())
