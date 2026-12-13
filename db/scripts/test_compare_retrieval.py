import bench_eval


def test_keyword_scores_are_the_bound_sql_counts_and_old_rank_api_stays_compatible():
    texts = {"p001": "계약 금액", "p002": "계약 내용", "p003": "계약 금액"}
    pool = ["p001", "p002"]
    rank = bench_eval.keyword_ranker()
    assert rank("계약 금액", texts, pool) == ["p001", "p002"]
    assert rank("계약 금액", texts, pool, with_scores=True) == [("p001", 2), ("p002", 1)]


def test_local_baselines_return_scores_over_the_same_neutral_pool():
    from pathlib import Path

    import numpy as np
    from compare_retrieval import LocalSearch

    from riskgraph.application.analysis import Evidence
    from riskgraph.application.retrieval_comparison import CandidatePool

    def embed(texts, query=False):
        return np.array([{"계약": [1, 0], "위험": [0, 1]}[text] for text in texts])

    pool = CandidatePool({key: Evidence(key, "D1", "", "2023-06-30", "", "", text, {}, "risk")
                          for key, text in [("p001", "계약"), ("p002", "위험")]})
    search = LocalSearch(embed, Path("unused"), Path("unused"))
    assert search.keyword("계약", pool) == [{"id": "p001", "score": 1}]
    assert search.vector("위험", pool) == [{"id": "p002", "score": 1}, {"id": "p001", "score": 0}]


def test_aggregate_keeps_all_controls_and_unmeasured_rows_out_of_partial_means():
    from compare_retrieval import summarize

    from riskgraph.application.analysis import Evidence
    from riskgraph.application.retrieval_comparison import ARMS

    passage = Evidence("e", "doc", "", "2023-06-30", "", "", "원문", {}, "risk")
    items = [{"id": "a", "gold": [[{"document_id": "doc", "quote": "원문"}]]},
             {"id": "b", "gold": []}]
    ok = {"status": "ok", "ranked": ["e"], "elapsed_ms": 4}
    empty = {"status": "no_evidence", "ranked": [], "elapsed_ms": None}
    failed = {"status": "unmeasured", "ranked": None, "elapsed_ms": 9}
    runs = {"a": {"arms": {arm: ok for arm in ARMS}},
            "b": {"arms": {arm: failed if arm == "B1" else empty for arm in ARMS}}}
    results = summarize(items, [passage], runs, {"a": {"e": "one"}})
    assert results["B0"]["recall@10"] == 1
    assert results["B0"]["precision_bounds@10"] == [0.1, 0.1]
    assert results["B0"]["requested"] == 2 and results["B0"]["scored"] == 1
    assert results["B1"]["unmeasured"] == ["b"]
    assert results["B1"]["recall@10"] is None


def test_paired_effect_keeps_added_and_displaced_evidence_separate_from_equal_scores():
    from compare_retrieval import compare_arms

    from riskgraph.application.retrieval_comparison import ARMS

    base = {"x": 0.5, "y": 1.0, "z": 0.0}
    summary: dict[str, dict] = {arm: {"per_question": base} for arm in ARMS}
    summary["E1"] = {"per_question": {"x": 1.0, "y": 0.5, "z": 0.0}}
    runs = {q: {"arms": {k: {"ranked": ["c", "b"] if k == "E1" else ["a", "b"]} for k in ARMS}}
            for q in base}
    effect = compare_arms(summary, runs)["E1-B2"]
    assert effect["mean_delta"] == 0
    assert effect["improved"] == ["x"] and effect["lost"] == ["y"] and effect["same"] == ["z"]
    assert effect["changes"]["z"] == {"added": ["c"], "displaced": ["a"], "delta": 0}
    summary["B2"] = {"unmeasured": ["x"]}
    assert compare_arms(summary, runs)["E1-B2"] is None


def test_path_control_counts_disclosed_bounds_and_actual_exclusions_separately():
    from compare_retrieval import path_diagnostics

    def traced(day, dropped):
        first = {"relation_id": "r1", "valid_from": "2023-06-30", "valid_to": None, "replaced_at": None}
        last = {"relation_id": "r2", "valid_from": None, "valid_to": None, "replaced_at": None}
        return {"paths": [[first, last]], "as_of": day, "company": "가나", "eligible": {},
                "arms": {"E2": {"excluded": dropped}}}
    runs = {"early": traced("2023-06-29", [{"reason": "not_started", "relations": ["r1", "r2"]}]),
            "today": traced("2023-06-30", []),
            "error": {"paths": None, "company": "가나", "eligible": {}}}
    diagnostics = path_diagnostics(runs, [])
    assert diagnostics["observed_paths"] == 2
    assert diagnostics["with_bounds"] == 2
    assert diagnostics["temporal_exclusions"] == 1
    assert diagnostics["unmeasured"] == ["error"]
    assert diagnostics["transactions"] == {}


def test_missing_embedding_model_keeps_keyword_result_and_new_run_never_uses_a_foreign_cache(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace

    import compare_retrieval as cli

    from riskgraph.application.analysis import Evidence

    evidence = Evidence("span", "doc", "", "2023-06-30", "", "", "원문", {"id": "가나"}, "risk")
    item = {"id": "q", "company": "가나", "as_of": "2023-06-30", "question": "원문",
            "gold": [[{"document_id": "doc", "quote": "원문"}]], "review": {"status": "draft"}}
    source = SimpleNamespace(snapshot=SimpleNamespace(snapshot="test", namespace="trial"), evidence=lambda: [evidence])
    monkeypatch.setattr(cli, "LocalAnalysisPorts", lambda: source)
    monkeypatch.setattr(bench_eval, "load_suite", lambda folder, snapshot: {"items": [item], "snapshot": snapshot})
    caches = []

    def unavailable(*args):
        caches.extend(args)
        raise FileNotFoundError("private diagnostic")

    monkeypatch.setattr(bench_eval, "embedder", unavailable)
    monkeypatch.setattr(cli, "bolt", unavailable)
    (tmp_path / "retrieval").mkdir()
    other = tmp_path / "retrieval/matrix.npz"
    other.write_bytes(b"foreign cache")
    judgments = tmp_path / "judgments.json"
    judgments.write_text('{"version":"draft","rows":[]}')
    args = SimpleNamespace(suite=tmp_path, judgments=judgments, librarian=tmp_path, minsync=tmp_path)
    assert not cli.run(args)
    folder, = (tmp_path / "retrieval/runs").iterdir()
    assert caches == [folder / "matrix.npz"] and other.read_bytes() == b"foreign cache"
    raw = (folder / "rankings.json").read_text()
    assert "private diagnostic" not in raw and "원문" not in raw
    data = json.loads(raw)
    assert data["sources"]["span"]["document_id"] == "doc"
    assert data["settings"]["embedding_failure"] == "FileNotFoundError"
    settings = data["settings"]
    assert settings["encoder"]["passage_prompt"] is None and settings["encoder"]["query_prompt"] == "query"
    assert len(settings["configuration_sha256"]) == 64
    assert {"dev03_keyword.sql", "bench_risk_paths.cypher", "autorag_hybrid.mjs"} <= settings["files"].keys()
    arms = json.loads((folder / "report.json").read_bytes())["arms"]
    assert arms["B0"]["recall@10"] == 1
    assert all(arms[k]["unmeasured"] == ["q"] for k in ("B1", "B2", "E1", "E2"))


def test_the_three_cases_used_to_design_the_parsers_are_reported_separately():
    from compare_retrieval import summarize

    from riskgraph.application.analysis import Evidence
    from riskgraph.application.retrieval_comparison import ARMS

    span = Evidence("e", "doc", "", "2023-06-30", "", "", "원문", {}, "risk")
    items = [{"id": k, "gold": [[{"document_id": "doc", "quote": "원문"}]]} for k in ("S1", "S2", "S3", "A01")]
    runs = {q["id"]: {"arms": {k: {"status": "ok", "ranked": [] if q["id"] == "S1" and k == "B2" else ["e"]}
                               for k in ARMS}} for q in items}
    result = summarize(items, [span], runs, {})
    assert result["B2"]["by_case"] == {
        "parser_examples": {"count": 3, "recall@10": 2/3}, "remaining": {"count": 1, "recall@10": 1},
    }
    assert result["E1"]["by_case"]["parser_examples"]["recall@10"] == 1
