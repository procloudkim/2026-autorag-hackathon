"""Run the five retrieval arms on an isolated, company- and cutoff-specific index."""

import argparse
import json
import os
from contextlib import ExitStack
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import bench_eval
import duckdb
from dev03_evidence import bolt

from riskgraph.adapters.analysis_runtime import LocalAnalysisPorts
from riskgraph.adapters.autorag_hybrid import (
    CLIENT,
    LIBRARIAN,
    MINSYNC,
    native_hybrid,
    stable_ranking,
)
from riskgraph.adapters.comparison_graph import ComparisonGraph
from riskgraph.application.retrieval_comparison import (
    ARMS,
    CandidatePool,
    retrieve,
    source_ref,
    transaction_checks,
)
from riskgraph.domain.retrieval_eval import recall
from riskgraph.domain.risk_paths import MAX_CANDIDATES, MAX_PATHS, SEED_COUNT, TOP_K


class LocalSearch:
    def __init__(self, embed, package: Path, minsync: Path):
        self.embed = embed
        self.package = package
        self.minsync = minsync
        self.rank = bench_eval.keyword_ranker()

    def keyword(self, question: str, pool: CandidatePool) -> list[dict]:
        scores = self.rank(question, pool.texts, list(pool.spans), with_scores=True)
        return [{"id": key, "score": score} for key, score in scores]

    def vector(self, question: str, pool: CandidatePool) -> list[dict]:
        if self.embed is None:
            raise RuntimeError("embedding unavailable")
        scores = self.embed(list(pool.texts.values())) @ self.embed([question], query=True)[0]
        hits = [{"id": key, "score": float(score)} for key, score in zip(pool.spans, scores, strict=True)]
        return sorted(hits, key=lambda hit: (-hit["score"], hit["id"]))

    def hybrid(self, question: str, pool: CandidatePool) -> list[dict]:
        if self.embed is None:
            raise RuntimeError("embedding unavailable")
        native = native_hybrid(question, pool, self.embed, self.package, self.minsync)
        rows = {hit["id"]: {"rank": i, **hit} for i, hit in enumerate(native, 1)}
        return [{**hit, "native": rows[hit["id"]]} for hit in stable_ranking(native)]


def summarize(items, library, runs, labels):
    if len(items) != len(runs) or {q["id"] for q in items} != runs.keys():
        raise ValueError("incomplete question set")
    chunks = {p.id: p for p in bench_eval.corpus(library)[0]}
    scored = [item for item in items if item["gold"]]
    if not scored:
        raise ValueError("no scorable questions")
    summary = {}
    for arm in ARMS:
        rows = {key: query["arms"][arm] for key, query in runs.items()}
        missing = [key for key, row in rows.items() if row["status"] == "unmeasured"]
        result = {"requested": len(rows), "scored": len(scored), "unmeasured": missing,
                  "recall@10": None, "precision@10": None, "precision_bounds@10": None}
        summary[arm] = result
        if missing:
            continue
        ranked = {key: row["ranked"] for key, row in rows.items()}
        recalls = {}
        for q in scored:
            passages = [chunks[k] for k in ranked[q["id"]]]
            score = recall(bench_eval.needs(q), passages, TOP_K)
            if score is None:
                raise ValueError("missing recall denominator")
            recalls[q["id"]] = score
        result["per_question"] = recalls
        result["recall@10"] = sum(recalls.values()) / len(scored)
        # EVALUATION.md lists the three cases used to write the filing parsers.
        by_case: dict[str, dict] = {}
        for group, original in (("parser_examples", True), ("remaining", False)):
            scores = [v for key, v in recalls.items() if (key in {"S1", "S2", "S3"}) == original]
            if scores:
                by_case[group] = {"count": len(scores), "recall@10": sum(scores) / len(scores)}
        result["by_case"] = by_case
        result["ranked"] = ranked
        bench_eval.add_precision(result, scored, labels)
        result.pop("ranked")
    return summary


def compare_arms(summary, runs):
    comparisons = {}
    for current, reference in (("E1", "B2"), ("E2", "E1"), ("E2", "B0"), ("E2", "B1")):
        key = f"{current}-{reference}"
        if any("per_question" not in summary[k] for k in (current, reference)):
            comparisons[key] = None
            continue
        changes: dict[str, dict] = {}
        for q, score in summary[current]["per_question"].items():
            before, after = (runs[q]["arms"][k]["ranked"] for k in (reference, current))
            changes[q] = {
                "delta": score - summary[reference]["per_question"][q],
                "added": [k for k in after if k not in before],
                "displaced": [k for k in before if k not in after],
            }
        comparisons[key] = {
            "mean_delta": sum(v["delta"] for v in changes.values()) / len(changes),
            "improved": [q for q, v in changes.items() if v["delta"] > 0],
            "same": [q for q, v in changes.items() if v["delta"] == 0],
            "lost": [q for q, v in changes.items() if v["delta"] < 0],
            "changes": changes,
        }
    return comparisons


def path_diagnostics(runs, library):
    by_id = {e.evidence_id: e for e in library}
    transactions, missing = {}, []
    paths = bounded = excluded = 0
    for key, run in runs.items():
        checks = transaction_checks(run["company"], [by_id[k] for k in run["eligible"].values()])
        if checks:
            transactions[key] = checks
        if run["paths"] is None or run["arms"]["E2"].get("status") == "unmeasured":
            missing.append(key)
            continue
        paths += len(run["paths"])
        bounded += sum(any(s["valid_from"] or s["valid_to"] or s["replaced_at"] for s in path)
                       for path in run["paths"])
        excluded += sum(p["reason"] != "path_budget" for p in run["arms"]["E2"].get("excluded", []))
    return {"observed_paths": paths, "with_bounds": bounded, "temporal_exclusions": excluded,
            "unmeasured": missing, "transactions": transactions}


def store(path: Path, payload: dict) -> str:
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2).encode()
    with path.open("xb") as handle:
        handle.write(data)
    return sha256(data).hexdigest()


def configuration() -> dict:
    db = bench_eval.ROOT / "db"
    inputs = [CLIENT, db / "duckdb/queries/dev03_keyword.sql", db / "neo4j/queries/bench_graph_inventory.cypher",
              db / "neo4j/queries/bench_risk_paths.cypher", db / "duckdb/queries/bench_known_times.sql"]
    settings = {
        "files": {path.name: sha256(path.read_bytes()).hexdigest() for path in inputs},
        "encoder": {"name": "Qwen3-Embedding-0.6B", "revision": bench_eval.EMBEDDING_REVISION, "device": "cpu",
                    "dtype": "float32", "normalized": True, "passage_prompt": None, "query_prompt": "query"},
        "librarian": LIBRARIAN, "minsync": MINSYNC, "language": "multilingual", "fusion": "RRF60, exact ties by opaque ID",
        "layout": "P", "scope": "company", "max_candidates": MAX_CANDIDATES,
        "seeds": SEED_COUNT, "max_paths": MAX_PATHS, "top_k": TOP_K,
    }
    settings["configuration_sha256"] = sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()
    return settings


def run(args) -> bool:
    source = LocalAnalysisPorts()
    library = source.evidence()
    snapshot = source.snapshot
    if snapshot is None:
        raise ValueError("missing active snapshot")
    suite = bench_eval.load_suite(args.suite, snapshot.snapshot)
    items = suite.pop("items")
    if bench_eval.validate(items, library):
        raise ValueError("source references no longer match")
    work = args.suite / "retrieval"
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = work / "runs" / run_id
    output.mkdir(mode=0o700, parents=True)
    print("retrieval", run_id, flush=True)
    cache = output / "matrix.npz"
    traces = {}
    settings = {
        **suite, **configuration(), "run_id": run_id, "namespace": snapshot.namespace,
        "generation_calls": 0, "external_requests": 0,
    }
    start = perf_counter()
    try:
        embed = bench_eval.embedder(cache)
    except Exception as error:
        embed = None
        settings["embedding_failure"] = type(error).__name__
    settings["embedding_load_ms"] = (perf_counter() - start) * 1000
    search = LocalSearch(embed, args.librarian, args.minsync)
    with ExitStack() as resources:
        try:
            driver = resources.enter_context(bolt())
            times = resources.enter_context(duckdb.connect(str(output / "times.duckdb")))
            graph = ComparisonGraph(driver, snapshot, times)
            settings["verified_edges"] = len(graph.edges)
        except Exception as error:
            graph = None
            settings["graph_failure"] = type(error).__name__
        for item in items:
            trace = retrieve(library, item["company"], item["as_of"], item["question"], search, graph)
            traces[item["id"]] = trace
            print(item["id"], len(trace["eligible"]), *(trace["arms"][arm]["status"] for arm in ARMS), flush=True)
    settings["embeddings_sha256"] = sha256(cache.read_bytes()).hexdigest() if cache.is_file() else None
    seen = {key for run in traces.values() for key in run["eligible"].values()}
    frozen = store(output / "rankings.json", {
        "settings": settings, "queries": traces,
        "sources": {s.evidence_id: source_ref(s) for s in library if s.evidence_id in seen},
        "relations": [e for e in graph.edges.values() if e["span_id"] in seen] if graph else None,
    })
    # Only grade once the retrievers have finished and their outputs are immutable.
    judgments = args.judgments.read_bytes()
    review = json.loads(judgments)
    labels = bench_eval.judgment_groups(items, library, review)
    summary = summarize(items, library, traces, labels)
    store(output / "report.json", {
        "rankings_sha256": frozen, "judgments_sha256": sha256(judgments).hexdigest(),
        "review": review["version"], "provisional": True,
        "arms": summary, "effects": compare_arms(summary, traces), "path_checks": path_diagnostics(traces, library),
    })
    for arm, result in summary.items():
        print(arm, result["recall@10"], result["precision_bounds@10"], "missing", result["unmeasured"])
    return not any(result["unmeasured"] for result in summary.values())


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("suite", "judgments", "librarian", "minsync"):
        parser.add_argument("--" + name, type=Path, required=True)
    raise SystemExit(0 if run(parser.parse_args()) else 1)
