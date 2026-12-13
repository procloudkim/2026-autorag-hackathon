import duckdb
import pytest

from riskgraph.adapters.comparison_graph import RelationTimes
from riskgraph.domain.risk_paths import Step


def test_end_and_replacement_must_be_published_and_inside_the_eligible_sources():
    old = Step("loan", "original", "2023-05-01")
    with duckdb.connect(":memory:") as db:
        times = RelationTimes(db)
        times.record("loan", "original", "2023-05-01", valid_from="2023-05-10")
        times.record("loan", "notice", "2023-06-01", valid_to="2023-05-20")
        times.record("loan", "new", "2023-06-12", replaced_at="2023-06-12")
        sources = ["original", "notice", "new"]
        early = times.known("2023-05-31", sources)["loan"]
        assert early == {"valid_from": "2023-05-10"}
        assert Step(old.relation_id, old.evidence_id, old.published_at, **early).exclusion("2023-05-31") is None
        assert times.known("2023-06-01", sources)["loan"] == {**early, "valid_to": "2023-05-20"}
        assert times.known("2023-06-12", sources)["loan"]["replaced_at"] == "2023-06-12"
        assert times.known("2023-06-30", ["original"])["loan"] == early


def test_conflicting_bounds_without_a_disclosed_replacement_fail_closed():
    with duckdb.connect(":memory:") as db:
        times = RelationTimes(db)
        times.record("loan", "one", "2023-05-01", valid_to="2023-05-25")
        times.record("loan", "two", "2023-05-15", valid_to="2023-05-20")
        with pytest.raises(ValueError):
            times.known("2023-05-20", ["one", "two"])


def test_replacement_date_is_the_publication_date():
    with duckdb.connect(":memory:") as db:
        times = RelationTimes(db)
        with pytest.raises(duckdb.ConstraintException):
            times.record("loan", "new", "2023-06-12", replaced_at="2023-05-01")


def graph_replay(tmp_path, monkeypatch, times, quote, *, kinds=("ANNOUNCED_LOAN_DECISION", "NAMES_LOAN_BORROWER")):
    from hashlib import sha256
    from pathlib import Path

    from neo4j import Record

    from riskgraph.adapters.analysis_runtime import ActiveETL
    from riskgraph.adapters.comparison_graph import ComparisonGraph
    from riskgraph.application.analysis import Evidence
    from riskgraph.application.retrieval_comparison import retrieve

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "db/scripts"))
    from dev03_etl import TABLES, stage

    snapshot = ActiveETL("test", "one", tmp_path / "source.db", tmp_path, tmp_path, tmp_path, {})
    names = {"a": "가나", "b": "공시", "c": "대상"}
    day = "2023-07-01"
    document = "DART-20230701000001"
    sha = sha256(quote.encode()).hexdigest()
    rows = {table: [] for table in TABLES}
    rows["source"].append(dict(source_id="source", url="url", raw_sha256=sha, filename="source"))
    rows["document"].append(dict(document_id=document, title="제목", published_at=day, date_span_id="notice", source_url="url"))
    rows["span"].append(dict(span_id="notice", document_id=document, source_id="source", page=1, start_offset=0,
                             end_offset=len(quote), quote=quote, location="본문", normalized_sha256=sha))
    triples = []
    for i, (origin, target) in enumerate([("a", "b"), ("b", "c")]):
        rows["relation"].append(dict(relation_id=f"r{i}", origin_id=origin, target_id=target, kind=kinds[i],
                                     span_id="notice", stance="risk"))
        triples.append((names[origin], kinds[i], names[target]))
    _, inventory, _, _ = stage(snapshot.warehouse, "test", "one", rows)
    material = Evidence("notice", document, "제목", day, "url", "본문", quote, names, "risk",
                        sha, 0, len(quote), tuple(triples), 1)
    earlier = Evidence("prior", "first", "제목", "2023-06-30", "url", "본문", "앞선 공시", names, "risk")
    citation = dict(source_url="url", source_sha256=sha, document_id=document, published_at=day,
                    page=1, location="본문", start_offset=0, end_offset=len(quote), quote=quote)

    class Local:
        def execute_query(self, query, params, **kwargs):
            if "allowed_ids" not in params:
                return [Record({**dict(list(e.items())[:8]), "published_at": day}) for e in inventory], None, None
            path = Record(dict(entities=list(names.values()), relations=list(kinds), relation_ids=["r0", "r1"],
                               evidence_ids=["notice", "notice"], lineage=[citation, citation]))
            return [path] if "notice" in params["allowed_ids"] else [], None, None

        def keyword(self, question, pool):
            return [{"id": key, "score": 1} for key in pool.spans]

        vector = hybrid = keyword

    ports = Local()
    library = [earlier, material]
    graph = ComparisonGraph(ports, snapshot, times)

    def replay(cutoff, extra=()):
        return retrieve(library + list(extra), "가나", cutoff, "계약?", ports, graph)
    return replay


def test_later_unreadable_period_affects_only_e2_that_uses_the_disclosure(tmp_path, monkeypatch):
    with duckdb.connect(":memory:") as db:
        replay = graph_replay(tmp_path, monkeypatch, db, "대여기간 시작일 2023-07-01 종료일 미정")
        before = replay("2023-06-30")
        assert before["arms"]["E2"]["ranked"] == ["prior"]
        now = replay("2023-07-01")
        assert now["arms"]["E1"]["selected"] == [["r0", "r1"]]
        assert now["arms"]["E2"]["status"] == "unmeasured"
        assert replay("2023-06-30")["arms"]["E2"]["ranked"] == ["prior"]


def test_provenance_mislabeled_as_risk_cannot_promote_a_source_path(tmp_path, monkeypatch):
    with duckdb.connect(":memory:") as db:
        replay = graph_replay(tmp_path, monkeypatch, db, "공시 원문", kinds=("FILED_DISCLOSURE", "HAS_SOURCE_SECTION"))
        trace = replay("2023-07-01")
        assert trace["paths"] == []
        for name in ("E1", "E2"):
            assert trace["arms"][name]["status"] == "no_path"
            assert trace["arms"][name]["ranked"] == trace["arms"]["B2"]["ranked"]


@pytest.mark.parametrize("notice,reason", [
    ("관련공시 접수번호 20230701000001 대여기간 종료일 2023-07-05", "expired"),
    ("정정대상 공시서류 접수번호 20230701000001 대여기간을 이 공시로 대체합니다.", "replaced"),
])
def test_later_notice_enters_through_the_verified_pool_only_when_disclosed(tmp_path, monkeypatch, notice, reason):
    from dataclasses import replace
    from hashlib import sha256

    from riskgraph.application.analysis import Evidence

    later = Evidence("later", "DART-20230710000002", "공시", "2023-07-10", "url", "본문", notice,
                     {"a": "가나"}, "provenance", sha256(notice.encode()).hexdigest(), 0, len(notice))
    with duckdb.connect(":memory:") as db:
        replay = graph_replay(tmp_path, monkeypatch, db, "금전대여 결정")
        assert replay("2023-07-09", [later])["arms"]["E2"]["selected"] == [["r0", "r1"]]
        wrong = replace(later, evidence_id="other", quote=notice.replace("20230701000001", "20230701000003"))
        assert replay("2023-07-10", [wrong])["arms"]["E2"]["selected"] == [["r0", "r1"]]
        trace = replay("2023-07-10", [later])
        assert trace["arms"]["E1"]["selected"] == [["r0", "r1"]]
        assert trace["arms"]["E2"]["excluded"] == [{"relations": ["r0", "r1"], "reason": reason}]
        assert replay("2023-07-09", [later])["arms"]["E2"]["selected"] == [["r0", "r1"]]


def test_conflict_on_an_unselected_contract_cannot_disable_an_independent_path():
    with duckdb.connect(":memory:") as db:
        times = RelationTimes(db)
        times.record("loan", "one", "2023-05-01", valid_to="2023-05-25")
        times.record("loan", "two", "2023-05-15", valid_to="2023-05-20")
        times.record("bond", "three", "2023-05-15", valid_from="2023-05-16")
        assert times.known("2023-05-20", ["one", "two", "three"], {"bond"}) == {
            "bond": {"valid_from": "2023-05-16"},
        }
